/*
 * verify.c — Correctness verification.
 *
 * Loads both the serial and parallel rainbow tables, sorts each by
 * end_hash, and confirms they contain exactly the same set of
 * (start_index, end_hash) chains. This proves the parallel version
 * produces correct results identical to the serial baseline.
 *
 * Usage: ./verify <serial_file> <parallel_file>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rainbow.h"

static Chain *load_table(const char *path, uint64_t *count_out) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "Could not open %s\n", path);
        exit(1);
    }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint64_t count = size / sizeof(Chain);
    Chain *table = malloc(count * sizeof(Chain));
    fread(table, sizeof(Chain), count, f);
    fclose(f);
    *count_out = count;
    return table;
}

int main(int argc, char *argv[]) {
    if (argc != 3) {
        fprintf(stderr, "Usage: %s <serial_file> <parallel_file>\n", argv[0]);
        return 1;
    }

    uint64_t n1, n2;
    Chain *t1 = load_table(argv[1], &n1);
    Chain *t2 = load_table(argv[2], &n2);

    if (n1 != n2) {
        printf("FAIL: different chain counts (serial=%llu, parallel=%llu)\n",
               (unsigned long long)n1, (unsigned long long)n2);
        return 1;
    }

    qsort(t1, n1, sizeof(Chain), chain_cmp);
    qsort(t2, n2, sizeof(Chain), chain_cmp);

    uint64_t mismatches = 0;
    for (uint64_t i = 0; i < n1; i++) {
        if (t1[i].start_index != t2[i].start_index ||
            memcmp(t1[i].end_hash, t2[i].end_hash, 16) != 0) {
            mismatches++;
        }
    }

    if (mismatches == 0) {
        printf("PASS: parallel table matches serial table exactly (%llu chains checked)\n",
               (unsigned long long)n1);
    } else {
        printf("FAIL: %llu mismatched chains out of %llu\n",
               (unsigned long long)mismatches, (unsigned long long)n1);
    }

    free(t1);
    free(t2);
    return mismatches == 0 ? 0 : 1;
}
