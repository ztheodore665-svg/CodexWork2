/*
 * Deterministic application callbacks required by lwIP's SNMPv3 agent.
 * The fuzz corpus uses engine ID 80:00:00:00:01 and user "lab". Authentication
 * and privacy stay disabled so the target exercises message parsing without
 * depending on a platform crypto backend.
 */
#include "lwip/apps/snmpv3.h"

#include <stddef.h>
#include <string.h>

#define FUZZ_ENGINE_ID_MAX 32U

static char fuzz_engine_id[FUZZ_ENGINE_ID_MAX] = { (char)0x80, 0, 0, 0, 1 };
static u8_t fuzz_engine_id_len = 5;
static u32_t fuzz_engine_boots = 1;
static u32_t fuzz_engine_time;

void
snmpv3_get_engine_id(const char **id, u8_t *len)
{
  *id = fuzz_engine_id;
  *len = fuzz_engine_id_len;
}

err_t
snmpv3_set_engine_id(const char *id, u8_t len)
{
  if ((id == NULL) && (len != 0)) {
    return ERR_ARG;
  }
  if (len > FUZZ_ENGINE_ID_MAX) {
    return ERR_VAL;
  }
  if (len != 0) {
    memcpy(fuzz_engine_id, id, len);
  }
  fuzz_engine_id_len = len;
  return ERR_OK;
}

u32_t
snmpv3_get_engine_boots(void)
{
  return fuzz_engine_boots;
}

void
snmpv3_set_engine_boots(u32_t boots)
{
  fuzz_engine_boots = boots;
}

u32_t
snmpv3_get_engine_time(void)
{
  return fuzz_engine_time;
}

void
snmpv3_reset_engine_time(void)
{
  fuzz_engine_time = 0;
}

err_t
snmpv3_get_user(const char *username, snmpv3_auth_algo_t *auth_algo,
                u8_t *auth_key, snmpv3_priv_algo_t *priv_algo, u8_t *priv_key)
{
  (void)auth_key;
  (void)priv_key;
  if ((username == NULL) || (strncmp(username, "lab", sizeof("lab")) != 0)) {
    return ERR_VAL;
  }
  if (auth_algo != NULL) {
    *auth_algo = SNMP_V3_AUTH_ALGO_INVAL;
  }
  if (priv_algo != NULL) {
    *priv_algo = SNMP_V3_PRIV_ALGO_INVAL;
  }
  return ERR_OK;
}

u8_t
snmpv3_get_amount_of_users(void)
{
  return 1;
}

err_t
snmpv3_get_user_storagetype(const char *username,
                            snmpv3_user_storagetype_t *storagetype)
{
  if ((username == NULL) || (strncmp(username, "lab", sizeof("lab")) != 0) ||
      (storagetype == NULL)) {
    return ERR_VAL;
  }
  *storagetype = SNMP_V3_USER_STORAGETYPE_PERMANENT;
  return ERR_OK;
}

err_t
snmpv3_get_username(char *username, u8_t index)
{
  if ((username == NULL) || (index != 0)) {
    return ERR_VAL;
  }
  memcpy(username, "lab", sizeof("lab"));
  return ERR_OK;
}
