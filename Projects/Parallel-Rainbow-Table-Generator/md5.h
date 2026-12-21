/*
 * Minimal, self-contained MD5 implementation.
 * Public domain (based on the widely-used RFC 1321 reference structure).
 * No external library (e.g. OpenSSL) is required to compile this project.
 */
#ifndef MD5_H
#define MD5_H

#include <stdint.h>
#include <stddef.h>

typedef struct {
    uint32_t state[4];
    uint64_t bitlen;
    unsigned char buffer[64];
    size_t buflen;
} MD5_CTX;

void md5_init(MD5_CTX *ctx);
void md5_update(MD5_CTX *ctx, const unsigned char *data, size_t len);
void md5_final(MD5_CTX *ctx, unsigned char digest[16]);

/* Convenience: hash `len` bytes of `data` and write the 16-byte digest. */
void md5_hash(const unsigned char *data, size_t len, unsigned char digest[16]);

/* Convert a 16-byte digest to a 32-char lowercase hex string (+ null terminator). */
void md5_to_hex(const unsigned char digest[16], char hex_out[33]);

#endif
