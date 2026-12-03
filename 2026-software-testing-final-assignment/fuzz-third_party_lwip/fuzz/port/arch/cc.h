#ifndef COURSE_LWIP_ARCH_CC_H
#define COURSE_LWIP_ARCH_CC_H
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
/* Memory-only NO_SYS port, shared by Linux and LLVM-MinGW. */
#define LWIP_ERRNO_STDINCLUDE 1
#define LWIP_PLATFORM_DIAG(x) do { printf x; } while (0)
#define LWIP_PLATFORM_ASSERT(x) do { \
    fprintf(stderr, "lwIP assertion: %s at %s:%d\n", x, __FILE__, __LINE__); \
    abort(); \
} while (0)
#endif
