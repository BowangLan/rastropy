/* Separate control for the Linux/glibc x86-64 fenv metadata tests.
 * No Python, NumPy or Rastropy dependency. Only counts leave this process.
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fenv.h>
#include <sched.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#if !defined(__x86_64__) || !defined(__GLIBC__)
#error This control requires x86-64 glibc.
#endif

_Static_assert(sizeof(fenv_t) == 32, "unexpected fenv_t");
_Static_assert(offsetof(fenv_t, __eip) == 12, "unexpected instruction pointer offset");
_Static_assert(offsetof(fenv_t, __mxcsr) == 28, "unexpected MXCSR offset");

enum { ROUNDS = 1024, MODES = 4 };
static const char *names[MODES] = {"capture", "integer", "yield", "sleep"};
struct result {
    int seed_drift, changed, zero_eip, other_bytes, errno_changed;
    int byte[sizeof(fenv_t)];
};

static int control(unsigned mode) {
    static volatile uint64_t sink;
    const struct timespec wait = {.tv_sec = 0, .tv_nsec = 100000};
    switch (mode) {
        case 0:
            return 0;
        case 1: {
            uint64_t value = 1;
            for (unsigned i = 0; i < 50000; i++)
                value = value * 6364136223846793005ULL + i;
            sink = value;
            return sink != value;
        }
        case 2:
            return sched_yield();
        default:
            return nanosleep(&wait, NULL);
    }
}

int main(void) {
    struct result rows[MODES] = {0};
    fenv_t seed = {0};
    volatile long double x = 0.25L;
    x += 0.75L;
    if (fegetenv(&seed) || !seed.__eip)
        return 2;
    for (unsigned i = 0; i < ROUNDS; i++) {
        for (unsigned j = 0; j < MODES; j++) {
            unsigned mode = (i + j) % MODES;
            struct result *s = &rows[mode];
            fenv_t before = {0}, after = {0};
            if (fesetenv(&seed))
                return 3;
            errno = EDOM;
            if (fegetenv(&before))
                return 4;
            if (memcmp(&seed, &before, sizeof seed) || errno != EDOM) {
                s->seed_drift++;
                continue;
            }
            if (control(mode) || fegetenv(&after))
                return 5;
            s->errno_changed += errno != EDOM;
            s->changed += memcmp(&before, &after, sizeof before) != 0;
            s->zero_eip += after.__eip == 0;
            for (unsigned k = 0; k < sizeof before; k++)
                s->byte[k] += ((unsigned char *)&before)[k] != ((unsigned char *)&after)[k];
            after.__eip = before.__eip; /* classify the in-memory snapshot only */
            s->other_bytes += memcmp(&before, &after, sizeof before) != 0;
        }
    }
    printf("{\"rounds\":%d,\"controls\":{", ROUNDS);
    for (unsigned m = 0; m < MODES; m++) {
        struct result *s = &rows[m];
        printf("%s\"%s\":{\"seed_drift\":%d,\"changed\":%d,\"zero_eip\":%d,"
               "\"outside_eip\":%d,\"errno_changed\":%d,\"bytes\":[",
               m ? "," : "", names[m], s->seed_drift, s->changed, s->zero_eip,
               s->other_bytes, s->errno_changed);
        for (unsigned k = 0; k < sizeof(fenv_t); k++)
            printf("%s%d", k ? "," : "", s->byte[k]);
        printf("]}");
    }
    puts("}}");
    return 0;
}
