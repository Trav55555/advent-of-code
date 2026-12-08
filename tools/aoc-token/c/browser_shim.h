/* Thin C99 OS/SQLite/libsecret adapter for aoc-token.
 *
 * Strictly scoped to querying the local user's own adventofcode.com session
 * cookie (host = '.adventofcode.com' or 'adventofcode.com', name = 'session').
 * All cryptographic decryption (PBKDF2-HMAC-SHA1, AES-128-CBC, SHA-256),
 * PKCS#7 unpadding, validation, and CLI orchestration live in pure Glyph.
 */
#ifndef BROWSER_SHIM_H
#define BROWSER_SHIM_H

#include <stdint.h>

/* Discover local browser cookie DB paths (newline-separated, newest mtime first).
 * browser_kind: 0 = Firefox (native/snap/flatpak), 1 = Chromium (Chrome/Chromium/Brave).
 * Returns byte length written to out, or negative errno on error.
 */
int64_t aoc_find_cookie_dbs(
    const uint8_t *home, int64_t home_len,
    int32_t browser_kind,
    uint8_t *out, int64_t cap
);

/* Safely copy Firefox cookies.sqlite (+wal/shm) to a private 0700 temp dir and
 * query moz_cookies for adventofcode.com session cookie.
 * Returns byte length written to out, 0 if not found, negative on error.
 */
int64_t aoc_query_firefox_cookie(
    const uint8_t *db_path, int64_t db_path_len,
    uint8_t *out, int64_t cap
);

/* Safely copy Chromium Cookies DB (+wal/shm) to a private 0700 temp dir and
 * query cookies for adventofcode.com session cookie.
 * Writes raw encrypted_value bytes into out_enc (or plaintext if unencrypted).
 * Returns byte length written to out_enc, 0 if not found, negative on error.
 */
int64_t aoc_query_chrome_cookie(
    const uint8_t *db_path, int64_t db_path_len,
    uint8_t *out_enc, int64_t enc_cap
);

/* Query host_key and meta.version for the most recent adventofcode.com session
 * cookie in a Chromium Cookies DB. Returns host_key length (0 if not found, <0 err).
 */
int64_t aoc_query_chrome_host(
    const uint8_t *db_path, int64_t db_path_len,
    uint8_t *out_host, int64_t host_cap
);

/* Query meta.version from a Chromium Cookies DB (returns version >= 0, or <0 on error). */
int32_t aoc_query_chrome_db_version(const uint8_t *db_path, int64_t db_path_len);

/* Look up Chromium Linux libsecret keyring password for app ("chrome", "chromium", "brave").
 * Returns secret length, 0 if unavailable/not found, negative on error.
 */
int64_t aoc_get_keyring_secret(
    const uint8_t *app, int64_t app_len,
    uint8_t *out, int64_t cap
);

/* Atomically write secret bytes to path with 0700 parent dir and 0600 file mode.
 * Returns 0 on success, negative errno on error.
 */
int32_t aoc_write_secret_file(
    const uint8_t *path, int64_t path_len,
    const uint8_t *data, int64_t data_len
);

#endif
