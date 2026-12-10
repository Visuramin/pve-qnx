#define _XOPEN_SOURCE 700
#include <sys/utsname.h>
#include <stdint.h>
#include <inttypes.h>
#include <limits.h>
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <locale.h>
#include <string.h>
int main(void) {
    struct utsname u;
    if (uname(&u) != 0 || !setlocale(LC_ALL, "C")) return 2;
#ifdef __QNXNTO__
    const int qnx = 1;
#else
    const int qnx = 0;
#endif
#if defined(__x86_64__)
    const char *arch = "x86_64";
#elif defined(__aarch64__)
    const char *arch = "aarch64";
#else
    const char *arch = "unsupported";
#endif
    puts("PVE100_FACTS_V2");
    printf("OS %s %s %s %d %s\n", u.sysname,u.release,u.machine,qnx,arch);
    printf("DOMAIN %jd %jd %jd %jd %d %zu %zu %zu\n",(intmax_t)LONG_MIN,(intmax_t)LONG_MAX,(intmax_t)INT64_MIN,(intmax_t)INT64_MAX,CHAR_BIT,sizeof(size_t)*CHAR_BIT,sizeof(int)*CHAR_BIT,sizeof(void*)*CHAR_BIT);
    printf("ERRNO %d %d %d %d %d %d %d %d %d %d %d %d %d %d\n",EAGAIN,EWOULDBLOCK,EDOM,EILSEQ,EINVAL,EOVERFLOW,ERANGE,ENOSYS,EDEADLK,EDEADLOCK,EBADMSG,EIO,EINTR,EOPNOTSUPP);
    return 0;
}
