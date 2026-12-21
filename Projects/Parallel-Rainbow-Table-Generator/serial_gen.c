/*
 * serial_gen.c — Serial baseline: generates a rainbow table of hash chains
 * using a single thread. This is T1, the baseline used to compute speedup
 * and efficiency once the parallel version is benchmarked.
 *
 * Usage: ./serial_gen <num_chains> <output_file>
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "rainbow.h"

int main(int argc, char *argv[]) {
    if (argc != 3) {
        fprintf(stderr, "Usage: %s <num_chains> <output_file>\n", argv[0]);
        return 1;
    }
    uint64_t num_chains = strtoull(argv[1], NULL, 10);
    const char *outfile = argv[2];

    Chain *table = malloc(num_chains * sizeof(Chain));
    if (!table) {
        fprintf(stderr, "Memory allocation failed\n");
        return 1;
    }

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);

    for (uint64_t i = 0; i < num_chains; i++) {
        /* Spread starting passwords across the keyspace. */
        uint64_t start_index = (i * (KEYSPACE_SIZE / num_chains)) % KEYSPACE_SIZE;
        table[i].start_index = start_index;
        run_chain(start_index, table[i].end_hash);
    }

    clock_gettime(CLOCK_MONOTONIC, &t1);
    double elapsed = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) / 1e9;

    FILE *f = fopen(outfile, "wb");
    if (!f) {
        fprintf(stderr, "Could not open output file\n");
        free(table);
        return 1;
    }
    fwrite(table, sizeof(Chain), num_chains, f);
    fclose(f);
    free(table);

    printf("[serial] chains=%llu time=%.4f sec -> %s\n",
           (unsigned long long)num_chains, elapsed, outfile);
    /* Also print just the number for easy parsing by the benchmark script. */
    fprintf(stderr, "%.6f\n", elapsed);
    return 0;
}
