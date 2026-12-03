#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>

extern "C" {
#include "lwip/apps/snmp.h"
#include "lwip/etharp.h"
#include "lwip/ethip6.h"
#include "lwip/init.h"
#include "lwip/nd6.h"
#include "lwip/netif.h"
#include "lwip/pbuf.h"
#include "netif/ethernet.h"
}

namespace {
constexpr size_t kMaxFrame = 8192;
uint32_t random_state = 0x12345678;
bool initialized;

err_t discard_output(netif *, pbuf *) { return ERR_OK; }

err_t interface_init(netif *interface) {
    const uint8_t mac[] = {0x02, 0, 0, 0, 0, 1};
    interface->name[0] = 'f';
    interface->name[1] = 'z';
    interface->mtu = 1500;
    interface->hwaddr_len = sizeof(mac);
    std::memcpy(interface->hwaddr, mac, sizeof(mac));
    interface->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP |
                       NETIF_FLAG_ETHERNET | NETIF_FLAG_IGMP | NETIF_FLAG_MLD6;
    interface->output = etharp_output;
    interface->output_ip6 = ethip6_output;
    interface->linkoutput = discard_output;
    return ERR_OK;
}

void initialize() {
    lwip_init();
    snmp_init();
    initialized = true;
}
}  // namespace

extern "C" u32_t sys_now(void) { return 0; }

extern "C" u32_t lwip_fuzz_rand(void) {
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    return random_state;
}

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    if (size == 0 || size > kMaxFrame) return 0;
    if (!initialized) initialize();
    random_state = 0x12345678;

    netif interface{};
    ip4_addr_t address, mask, gateway;
    IP4_ADDR(&address, 192, 0, 2, 1);
    IP4_ADDR(&mask, 255, 255, 255, 0);
    IP4_ADDR(&gateway, 192, 0, 2, 254);
    if (!netif_add(&interface, &address, &mask, &gateway, nullptr,
                   interface_init, ethernet_input)) {
        std::fprintf(stderr, "snmpv3_fuzzer: netif_add failed\n");
        return 0;
    }
    netif_set_default(&interface);
    netif_create_ip6_linklocal_address(&interface, 1);
    netif_ip6_addr_set_state(&interface, 0, IP6_ADDR_PREFERRED);
    netif_set_up(&interface);
    netif_set_link_up(&interface);

    pbuf *packet = pbuf_alloc(PBUF_RAW, static_cast<u16_t>(size), PBUF_RAM);
    if (packet) {
        if (pbuf_take(packet, data, static_cast<u16_t>(size)) != ERR_OK) {
            pbuf_free(packet);
        } else {
            err_t error = interface.input(packet, &interface);
            if (error != ERR_OK) pbuf_free(packet);
        }
    }

    netif_set_down(&interface);
    netif_set_link_down(&interface);
    etharp_cleanup_netif(&interface);
    nd6_cleanup_netif(&interface);
    netif_remove(&interface);
    return 0;
}
