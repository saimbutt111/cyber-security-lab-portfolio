/*
 * crack.c — Uses a generated rainbow table to recover a password from
 * its MD5 hash (the "lookup" phase of the attack).
 *
 * Usage:
 *   ./crack <table_file> <hex_md5_hash>       Crack an arbitrary hash
 *   ./crack <table_file> --word <password>    Hash a word first, then
 *                                              crack it (handy for demos
 *                                              and self-testing)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rainbow.h"
#include "md5.h"

static Chain *load_table(const char *path, uint64_t *count_out) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "Could not open table file: %s\n", path);
        exit(1);
    }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint64_t count = size / sizeof(Chain);
    Chain *table = malloc(count * sizeof(Chain));
    if (fread(table, sizeof(Chain), count, f) != count) {
        fprintf(stderr, "Warning: short read while loading table\n");
    }
    fclose(f);
    *count_out = count;
    return table;
}

static void hex_to_bytes(const char *hex, unsigned char out[16]) {
    for (int i = 0; i < 16; i++) {
        unsigned int byte;
        sscanf(hex + i * 2, "%2x", &byte);
        out[i] = (unsigned char)byte;
    }
}

/* Attempt to crack `target` against the sorted table. Returns 1 and fills
 * `found_password` if successful, 0 otherwise. */
int crack_hash(const unsigned char target[16], Chain *table, uint64_t n,
                char found_password[PW_LEN + 1]) {
    for (int k = CHAIN_LEN - 1; k >= 0; k--) {
        unsigned char cur_hash[16];
        memcpy(cur_hash, target, 16);

        for (int s = k; s < CHAIN_LEN; s++) {
            uint64_t idx = reduce_hash(cur_hash, s);
            char pw[PW_LEN + 1];
            index_to_password(idx, pw);
            md5_hash((const unsigned char *)pw, PW_LEN, cur_hash);
        }

        /* cur_hash should now equal some chain's end_hash if our guess
         * about position k was correct. Binary search the sorted table. */
        Chain key;
        memcpy(key.end_hash, cur_hash, 16);
        Chain *match = bsearch(&key, table, n, sizeof(Chain), chain_cmp);
        if (!match) continue;

        /* Candidate found — regenerate that chain from its start and
         * check every step for an exact hash match (confirms correctness
         * and handles rare reduction collisions). */
        uint64_t current = match->start_index;
        for (int step = 0; step < CHAIN_LEN; step++) {
            char pw[PW_LEN + 1];
            index_to_password(current, pw);
            unsigned char h[16];
            md5_hash((const unsigned char *)pw, PW_LEN, h);
            if (memcmp(h, target, 16) == 0) {
                strcpy(found_password, pw);
                return 1;
            }
            current = reduce_hash(h, step);
        }
        /* False positive (rare hash/reduction collision) — keep searching. */
    }
    return 0;
}

int main(int argc, char *argv[]) {
    if (argc != 3 && argc != 4) {
        fprintf(stderr, "Usage:\n");
        fprintf(stderr, "  %s <table_file> <hex_md5_hash>\n", argv[0]);
        fprintf(stderr, "  %s <table_file> --word <password>\n", argv[0]);
        return 1;
    }

    uint64_t n;
    Chain *table = load_table(argv[1], &n);
    qsort(table, n, sizeof(Chain), chain_cmp);

    unsigned char target[16];
    char original_word[256] = "";
    int self_test = 0;

    if (argc == 4 && strcmp(argv[2], "--word") == 0) {
        self_test = 1;
        strncpy(original_word, argv[3], sizeof(original_word) - 1);
        md5_hash((const unsigned char *)argv[3], strlen(argv[3]), target);
        char hex[33];
        md5_to_hex(target, hex);
        printf("Hashing \"%s\" -> %s\n", argv[3], hex);
    } else if (argc == 3 && strlen(argv[2]) == 32) {
        hex_to_bytes(argv[2], target);
    } else {
        fprintf(stderr, "Expected a 32-character hex MD5 hash, or --word <password>.\n");
        free(table);
        return 1;
    }

    char found[PW_LEN + 1] = "";
    int ok = crack_hash(target, table, n, found);

    if (ok) {
        printf("CRACKED: password = \"%s\"\n", found);
        if (self_test) {
            printf(strcmp(found, original_word) == 0
                   ? "Self-test PASSED (recovered password matches original)\n"
                   : "Self-test WARNING (recovered a different password with the same hash)\n");
        }
    } else {
        printf("NOT FOUND: hash not present in this rainbow table "
               "(password outside the trained keyspace, or the hash is salted)\n");
    }

    free(table);
    return ok ? 0 : 1;
}
