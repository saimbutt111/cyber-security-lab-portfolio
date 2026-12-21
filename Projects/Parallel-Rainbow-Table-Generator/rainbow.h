#ifndef RAINBOW_H
#define RAINBOW_H

#include <stdint.h>
#include <stddef.h>

/* ---- Keyspace configuration ----
 * Passwords are fixed-length strings over a small character set.
 * This keeps the project fast enough to run and demo on a laptop,
 * while still being a real, non-trivial keyspace.
 */
#define PW_LEN 4                         /* password length                */
#define CHARSET "abcdefghijklmnopqrstuvwxyz0123456789"
#define CHARSET_SIZE 36                  /* strlen(CHARSET)                 */
#define KEYSPACE_SIZE 1679616ULL         /* 36^4 possible passwords         */

#define CHAIN_LEN 1000                   /* hash/reduce steps per chain     */

typedef struct {
    uint64_t start_index;   /* index of the starting password of the chain */
    unsigned char end_hash[16]; /* MD5 digest at the end of the chain      */
} Chain;

/* Convert a password index (0 .. KEYSPACE_SIZE-1) into its password string. */
void index_to_password(uint64_t index, char out[PW_LEN + 1]);

/* Reduction function: turns a hash + chain step into a new password index.
 * Different steps must use different reduction rules, or every chain
 * would collapse onto the same sequence of passwords. */
uint64_t reduce_hash(const unsigned char hash[16], int step);

/* Run one full chain starting at `start_index`, writing the final hash
 * into `end_hash`. Returns nothing; this is the "expensive" per-chain work
 * that gets parallelized. */
void run_chain(uint64_t start_index, unsigned char end_hash[16]);

/* Compare function for qsort/bsearch on Chain, ordered by end_hash. */
int chain_cmp(const void *a, const void *b);

#endif
