// Phase 0 の項目10: `drive.py` の往復の測定だけを C で行う。Python の駆動の分を除いた値を見る。
//
//   gcc -O2 -o /tmp/drive uar/portd/drive.c
//   /tmp/drive BINARY [ROUNDS]
//
// 1往復は、13バイトの要求(inject、tick、drain を1つにまとめた操作)を子プロセスの標準入力に
// 書き、13バイトの応答を標準出力から読むまでである。
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static int in_order(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x < y ? -1 : x > y;
}

static uint64_t now(void) {
    struct timespec at;
    clock_gettime(CLOCK_MONOTONIC, &at);
    return (uint64_t)at.tv_sec * 1000000000u + (uint64_t)at.tv_nsec;
}

static int all(int file, unsigned char *bytes, size_t count, int writes) {
    size_t done = 0;
    while (done < count) {
        ssize_t more = writes ? write(file, bytes + done, count - done) : read(file, bytes + done, count - done);
        if (more <= 0) return 0;
        done += (size_t)more;
    }
    return 1;
}

int main(int count, char **words) {
    if (count < 2) return 64;
    size_t rounds = count > 2 ? strtoul(words[2], 0, 10) : 100000, warm_up = 1000;
    int to_child[2], from_child[2];
    if (pipe(to_child) || pipe(from_child)) return 1;
    pid_t child = fork();
    if (child < 0) return 1;
    if (child == 0) {
        dup2(to_child[0], 0);
        dup2(from_child[1], 1);
        close(to_child[1]);
        close(from_child[0]);
        execl(words[1], words[1], (char *)0);
        _exit(127);
    }
    close(to_child[0]);
    close(from_child[1]);
    uint64_t *samples = malloc(rounds * sizeof *samples);
    for (size_t round = 0; round < warm_up + rounds; round++) {
        uint64_t value = 0x0102030405060000u + round, got = 0;
        unsigned char request[13] = {0, 0, 0, 9, 4}, reply[13];
        for (int i = 0; i < 8; i++) request[5 + i] = (unsigned char)(value >> (56 - 8 * i));
        uint64_t start = now();
        if (!all(to_child[1], request, 13, 1) || !all(from_child[0], reply, 13, 0)) return 2;
        uint64_t end = now();
        for (int i = 0; i < 8; i++) got = got << 8 | reply[5 + i];
        if (reply[3] != 9 || reply[4] != 0 || got != value) return 3;
        if (round >= warm_up) samples[round - warm_up] = end - start;
    }
    qsort(samples, rounds, sizeof *samples, in_order);
    double sum = 0;
    for (size_t i = 0; i < rounds; i++) sum += (double)samples[i];
    printf("one frame (inject, tick, drain), driven from C: n=%zu median=%.1fus p99=%.1fus p99.9=%.1fus max=%.1fus mean=%.1fus\n",
           rounds, samples[rounds / 2] / 1e3, samples[rounds * 99 / 100] / 1e3, samples[rounds * 999 / 1000] / 1e3,
           samples[rounds - 1] / 1e3, sum / (double)rounds / 1e3);
    return 0;
}
