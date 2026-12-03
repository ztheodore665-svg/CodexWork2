#ifndef COURSE_LWIP_VULN_REPRO_OPTS_H
#define COURSE_LWIP_VULN_REPRO_OPTS_H

/* Reuse the course receive-path profile, then opt in only to the two audited apps. */
#include "../lwipopts.h"

/* mDNS stores per-netif responder state in a dynamically allocated client slot. */
#define LWIP_NUM_NETIF_CLIENT_DATA 1
#define LWIP_MDNS_RESPONDER 1
#define LWIP_MDNS_SEARCH 1
#define LWIP_SNMP 1
/* SNMP's built-in MIB2 implementation requires MIB2 statistics. */
#define MIB2_STATS 1
#define SNMP_USE_NETCONN 0
#define SNMP_USE_RAW 1
#define LWIP_SNMP_V3 1
#define LWIP_SNMP_V3_MBEDTLS 0
#define LWIP_SNMP_V3_CRYPTO 0

#endif
