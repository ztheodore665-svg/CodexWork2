#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
extern "C" {
#include "lwip/init.h"
#include "lwip/netif.h"
#include "lwip/pbuf.h"
#include "lwip/udp.h"
#include "lwip/tcp.h"
#include "lwip/priv/tcp_priv.h"
#include "lwip/etharp.h"
#include "lwip/ethip6.h"
#include "lwip/igmp.h"
#include "lwip/nd6.h"
#include "netif/ethernet.h"
}
namespace {
constexpr size_t kMaxFrame = 4096;
constexpr u16_t kPort = 12345;
uint32_t random_state = 0x12345678;
bool initialized;
// No host sockets or physical network interfaces are used.
err_t discard_output(netif *, pbuf *) { return ERR_OK; }
err_t interface_igmp_mac_filter(netif *, const ip4_addr_t *, enum netif_mac_filter_action) {
    return ERR_OK;
}
void udp_receive(void *, udp_pcb *, pbuf *packet, const ip_addr_t *, u16_t) {
    if (packet) pbuf_free(packet);
}
err_t tcp_receive(void *, tcp_pcb *pcb, pbuf *packet, err_t) {
    if (packet) { tcp_recved(pcb, packet->tot_len); pbuf_free(packet); }
    else tcp_close(pcb);
    return ERR_OK;
}
err_t tcp_accept_connection(void *, tcp_pcb *pcb, err_t) {
    tcp_recv(pcb, tcp_receive);
    return ERR_OK;
}
err_t interface_init(netif *interface) {
    const uint8_t mac[] = {0x02, 0, 0, 0, 0, 1};
    interface->name[0] = 'f'; interface->name[1] = 'z';
    interface->mtu = 1500;
    interface->hwaddr_len = sizeof(mac);
    std::memcpy(interface->hwaddr, mac, sizeof(mac));
    interface->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP |
                       NETIF_FLAG_ETHERNET | NETIF_FLAG_IGMP | NETIF_FLAG_MLD6;
    interface->output = etharp_output;
    interface->output_ip6 = ethip6_output;
    interface->linkoutput = discard_output;
    interface->igmp_mac_filter = interface_igmp_mac_filter;
    return ERR_OK;
}
void initialize() {
    lwip_init();
    udp_pcb *udp = udp_new_ip_type(IPADDR_TYPE_ANY);
    if (!udp || udp_bind(udp, IP_ANY_TYPE, kPort) != ERR_OK) std::abort();
    udp_recv(udp, udp_receive, nullptr);
    udp_set_flags(udp, SOF_BROADCAST);
    udp_pcb *mdns_udp = udp_new_ip_type(IPADDR_TYPE_V4);
    if (!mdns_udp || udp_bind(mdns_udp, IP_ANY_TYPE, 5353) != ERR_OK) std::abort();
    udp_recv(mdns_udp, udp_receive, nullptr);
    // The default lwIP ephemeral range starts at 49152; the first allocated port is 49153.
    udp_pcb *ephemeral_udp = udp_new_ip_type(IPADDR_TYPE_V4);
    if (!ephemeral_udp || udp_bind(ephemeral_udp, IP_ANY_TYPE, 0) != ERR_OK) std::abort();
    udp_recv(ephemeral_udp, udp_receive, nullptr);
    tcp_pcb *tcp = tcp_new_ip_type(IPADDR_TYPE_ANY);
    if (!tcp || tcp_bind(tcp, IP_ANY_TYPE, kPort) != ERR_OK) std::abort();
    tcp_pcb *listener = tcp_listen(tcp);
    if (!listener) std::abort();
    tcp_accept(listener, tcp_accept_connection);
    initialized = true;
}
}
extern "C" u32_t sys_now(void) { return 0; }
extern "C" u32_t lwip_fuzz_rand(void) {
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    return random_state;
}
extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    if (!size || size > kMaxFrame) return 0;
    if (!initialized) initialize();
    random_state = 0x12345678;
    // Recreate the interface for every frame, including ARP/ND/IGMP state.
    netif interface{};
    ip4_addr_t address, mask, gateway;
    IP4_ADDR(&address, 192, 0, 2, 1);
    IP4_ADDR(&mask, 255, 255, 255, 0);
    IP4_ADDR(&gateway, 192, 0, 2, 254);
    if (!netif_add(&interface, &address, &mask, &gateway, nullptr,
                   interface_init, ethernet_input)) std::abort();
    netif_set_default(&interface);
    netif_create_ip6_linklocal_address(&interface, 1);
    netif_ip6_addr_set_state(&interface, 0, IP6_ADDR_PREFERRED);
    netif_set_up(&interface);
    netif_set_link_up(&interface);
    // Model a multicast-enabled link so IGMP control frames and multicast UDP reach input.
    ip4_addr_t multicast_group;
    IP4_ADDR(&multicast_group, 224, 0, 0, 251);
    if (igmp_joingroup_netif(&interface, &multicast_group) != ERR_OK) std::abort();
    pbuf *packet = pbuf_alloc(PBUF_RAW, static_cast<u16_t>(size), PBUF_RAM);
    if (packet) {
        if (pbuf_take(packet, data, static_cast<u16_t>(size)) != ERR_OK) pbuf_free(packet);
        else {
            // ERR_OK transfers ownership to ethernet_input, even on drops.
            err_t error = interface.input(packet, &interface);
            if (error != ERR_OK) pbuf_free(packet);
        }
    }
    // A SYN can allocate a PCB. Free transient connections, retain listeners.
    while (tcp_active_pcbs) tcp_abort(tcp_active_pcbs);
    while (tcp_tw_pcbs) tcp_abort(tcp_tw_pcbs);
    netif_set_down(&interface);
    netif_set_link_down(&interface);
    etharp_cleanup_netif(&interface);
    nd6_cleanup_netif(&interface);
    netif_remove(&interface);
    return 0;
}
