#define _POSIX_C_SOURCE 200809L
#include "browser_shim.h"

#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <sqlite3.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static bool copy_to_cstr(const uint8_t *src, int64_t len, char *dst, size_t cap) {
    if (len < 0 || (size_t)len >= cap) {
        return false;
    }
    if (len > 0) {
        if (!src || memchr(src, 0, (size_t)len) != NULL) {
            return false;
        }
        memcpy(dst, src, (size_t)len);
    }
    dst[len] = '\0';
    return true;
}

typedef struct {
    char path[PATH_MAX];
    time_t mtime;
} DbEntry;

static int cmp_db_entry(const void *a, const void *b) {
    const DbEntry *ea = (const DbEntry *)a;
    const DbEntry *eb = (const DbEntry *)b;
    if (ea->mtime < eb->mtime) return 1;
    if (ea->mtime > eb->mtime) return -1;
    return strcmp(ea->path, eb->path);
}

static void maybe_add_file(const char *path, DbEntry *entries, int *count, int max_entries) {
    if (*count >= max_entries) {
        return;
    }
    struct stat st;
    if (stat(path, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0) {
        for (int i = 0; i < *count; i++) {
            if (strcmp(entries[i].path, path) == 0) {
                return;
            }
        }
        snprintf(entries[*count].path, sizeof(entries[*count].path), "%s", path);
        entries[*count].mtime = st.st_mtime;
        (*count)++;
    }
}

static void scan_profile_root(
    const char *root,
    const char *leaf,
    DbEntry *entries,
    int *count,
    int max_entries
) {
    DIR *d = opendir(root);
    if (!d) {
        return;
    }
    struct dirent *ent;
    while ((ent = readdir(d)) != NULL) {
        if (ent->d_name[0] == '.') {
            continue;
        }
        char cand[PATH_MAX];
        int n = snprintf(cand, sizeof(cand), "%s/%s/%s", root, ent->d_name, leaf);
        if (n > 0 && (size_t)n < sizeof(cand)) {
            maybe_add_file(cand, entries, count, max_entries);
        }
    }
    closedir(d);
}

int64_t aoc_find_cookie_dbs(
    const uint8_t *home, int64_t home_len,
    int32_t browser_kind,
    uint8_t *out, int64_t cap
) {
    char h[PATH_MAX];
    if (!copy_to_cstr(home, home_len, h, sizeof(h)) || !out || cap <= 0) {
        return -EINVAL;
    }
    DbEntry entries[64];
    int count = 0;
    char root[PATH_MAX];

    if (browser_kind == 0) {
        const char *ff_roots[] = {
            ".mozilla/firefox",
            "snap/firefox/common/.mozilla/firefox",
            ".var/app/org.mozilla.firefox/.mozilla/firefox",
            ".zen",
        };
        for (size_t i = 0; i < sizeof(ff_roots) / sizeof(ff_roots[0]); i++) {
            int n = snprintf(root, sizeof(root), "%s/%s", h, ff_roots[i]);
            if (n > 0 && (size_t)n < sizeof(root)) {
                scan_profile_root(root, "cookies.sqlite", entries, &count, 64);
            }
        }
    } else {
        const char *ch_roots[] = {
            ".config/google-chrome",
            ".config/chromium",
            ".config/BraveSoftware/Brave-Browser",
            ".config/vivaldi",
        };
        for (size_t i = 0; i < sizeof(ch_roots) / sizeof(ch_roots[0]); i++) {
            int n = snprintf(root, sizeof(root), "%s/%s", h, ch_roots[i]);
            if (n > 0 && (size_t)n < sizeof(root)) {
                scan_profile_root(root, "Cookies", entries, &count, 64);
                scan_profile_root(root, "Network/Cookies", entries, &count, 64);
            }
        }
    }

    if (count > 1) {
        qsort(entries, (size_t)count, sizeof(DbEntry), cmp_db_entry);
    }

    int64_t pos = 0;
    for (int i = 0; i < count; i++) {
        size_t plen = strlen(entries[i].path);
        if (pos + (int64_t)plen + 1 > cap) {
            break;
        }
        memcpy(out + pos, entries[i].path, plen);
        pos += (int64_t)plen;
        out[pos++] = '\n';
    }
    return pos;
}

static bool copy_file_raw(const char *src, const char *dst) {
    int in_fd = open(src, O_RDONLY);
    if (in_fd < 0) {
        return false;
    }
    int out_fd = open(dst, O_CREAT | O_WRONLY | O_TRUNC, 0600);
    if (out_fd < 0) {
        close(in_fd);
        return false;
    }
    uint8_t buf[16384];
    ssize_t n;
    bool ok = true;
    while ((n = read(in_fd, buf, sizeof(buf))) > 0) {
        ssize_t off = 0;
        while (off < n) {
            ssize_t w = write(out_fd, buf + off, (size_t)(n - off));
            if (w <= 0) {
                ok = false;
                break;
            }
            off += w;
        }
        if (!ok) {
            break;
        }
    }
    if (n < 0) {
        ok = false;
    }
    close(in_fd);
    close(out_fd);
    return ok;
}

typedef struct {
    char dir[64];
    char db[128];
    char wal[128];
    char shm[128];
} TempDbCopy;

static bool stage_db_copy(const char *orig_path, TempDbCopy *tmp) {
    memset(tmp, 0, sizeof(*tmp));
    snprintf(tmp->dir, sizeof(tmp->dir), "/tmp/aoc-token-XXXXXX");
    if (!mkdtemp(tmp->dir)) {
        return false;
    }
    (void)chmod(tmp->dir, 0700);
    snprintf(tmp->db, sizeof(tmp->db), "%s/cookies.db", tmp->dir);
    snprintf(tmp->wal, sizeof(tmp->wal), "%s/cookies.db-wal", tmp->dir);
    snprintf(tmp->shm, sizeof(tmp->shm), "%s/cookies.db-shm", tmp->dir);

    if (!copy_file_raw(orig_path, tmp->db)) {
        rmdir(tmp->dir);
        return false;
    }

    char src_wal[PATH_MAX];
    char src_shm[PATH_MAX];
    int nw = snprintf(src_wal, sizeof(src_wal), "%s-wal", orig_path);
    int ns = snprintf(src_shm, sizeof(src_shm), "%s-shm", orig_path);
    if (nw > 0 && (size_t)nw < sizeof(src_wal)) {
        (void)copy_file_raw(src_wal, tmp->wal);
    }
    if (ns > 0 && (size_t)ns < sizeof(src_shm)) {
        (void)copy_file_raw(src_shm, tmp->shm);
    }
    return true;
}

static void cleanup_db_copy(const TempDbCopy *tmp) {
    if (tmp->wal[0]) unlink(tmp->wal);
    if (tmp->shm[0]) unlink(tmp->shm);
    if (tmp->db[0]) unlink(tmp->db);
    if (tmp->dir[0]) rmdir(tmp->dir);
}

int64_t aoc_query_firefox_cookie(
    const uint8_t *db_path, int64_t db_path_len,
    uint8_t *out, int64_t cap
) {
    char path[PATH_MAX];
    if (!copy_to_cstr(db_path, db_path_len, path, sizeof(path)) || !out || cap <= 0) {
        return -EINVAL;
    }
    TempDbCopy tmp;
    if (!stage_db_copy(path, &tmp)) {
        return -EIO;
    }

    sqlite3 *db = NULL;
    int64_t res = 0;
    if (sqlite3_open_v2(tmp.db, &db, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK) {
        res = -EIO;
        goto done;
    }
    const char *sql =
        "SELECT value FROM moz_cookies "
        "WHERE (host = '.adventofcode.com' OR host = 'adventofcode.com') "
        "AND name = 'session' "
        "ORDER BY expiry DESC LIMIT 1";
    sqlite3_stmt *stmt = NULL;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) != SQLITE_OK) {
        res = -EINVAL;
        goto done;
    }
    if (sqlite3_step(stmt) == SQLITE_ROW) {
        const void *val = sqlite3_column_blob(stmt, 0);
        int n = sqlite3_column_bytes(stmt, 0);
        if (val && n > 0 && (int64_t)n <= cap) {
            memcpy(out, val, (size_t)n);
            res = (int64_t)n;
        }
    }
    sqlite3_finalize(stmt);

done:
    if (db) sqlite3_close(db);
    cleanup_db_copy(&tmp);
    return res;
}

int64_t aoc_query_chrome_cookie(
    const uint8_t *db_path, int64_t db_path_len,
    uint8_t *out_enc, int64_t enc_cap
) {
    char path[PATH_MAX];
    if (!copy_to_cstr(db_path, db_path_len, path, sizeof(path)) || !out_enc || enc_cap <= 0) {
        return -EINVAL;
    }
    TempDbCopy tmp;
    if (!stage_db_copy(path, &tmp)) {
        return -EIO;
    }

    sqlite3 *db = NULL;
    int64_t res = 0;
    if (sqlite3_open_v2(tmp.db, &db, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK) {
        res = -EIO;
        goto done;
    }
    const char *sql =
        "SELECT encrypted_value, value FROM cookies "
        "WHERE (host_key = '.adventofcode.com' OR host_key = 'adventofcode.com') "
        "AND name = 'session' "
        "ORDER BY expires_utc DESC LIMIT 1";
    sqlite3_stmt *stmt = NULL;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) != SQLITE_OK) {
        res = -EINVAL;
        goto done;
    }
    if (sqlite3_step(stmt) == SQLITE_ROW) {
        const void *enc = sqlite3_column_blob(stmt, 0);
        int n_enc = sqlite3_column_bytes(stmt, 0);
        const void *plain = sqlite3_column_blob(stmt, 1);
        int n_plain = sqlite3_column_bytes(stmt, 1);
        if (plain && n_plain > 0 && (int64_t)n_plain + 4 <= enc_cap) {
            memcpy(out_enc, "raw:", 4);
            memcpy(out_enc + 4, plain, (size_t)n_plain);
            res = (int64_t)n_plain + 4;
        } else if (enc && n_enc > 0 && (int64_t)n_enc <= enc_cap) {
            memcpy(out_enc, enc, (size_t)n_enc);
            res = (int64_t)n_enc;
        }
    }
    sqlite3_finalize(stmt);

done:
    if (db) sqlite3_close(db);
    cleanup_db_copy(&tmp);
    return res;
}

int64_t aoc_query_chrome_host(
    const uint8_t *db_path, int64_t db_path_len,
    uint8_t *out_host, int64_t host_cap
) {
    char path[PATH_MAX];
    if (!copy_to_cstr(db_path, db_path_len, path, sizeof(path)) || !out_host || host_cap <= 0) {
        return -EINVAL;
    }
    TempDbCopy tmp;
    if (!stage_db_copy(path, &tmp)) {
        return -EIO;
    }

    sqlite3 *db = NULL;
    int64_t res = 0;
    if (sqlite3_open_v2(tmp.db, &db, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK) {
        res = -EIO;
        goto done;
    }
    const char *sql =
        "SELECT host_key FROM cookies "
        "WHERE (host_key = '.adventofcode.com' OR host_key = 'adventofcode.com') "
        "AND name = 'session' "
        "ORDER BY expires_utc DESC LIMIT 1";
    sqlite3_stmt *stmt = NULL;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) != SQLITE_OK) {
        res = -EINVAL;
        goto done;
    }
    if (sqlite3_step(stmt) == SQLITE_ROW) {
        const void *val = sqlite3_column_blob(stmt, 0);
        int n = sqlite3_column_bytes(stmt, 0);
        if (val && n > 0 && (int64_t)n <= host_cap) {
            memcpy(out_host, val, (size_t)n);
            res = (int64_t)n;
        }
    }
    sqlite3_finalize(stmt);

done:
    if (db) sqlite3_close(db);
    cleanup_db_copy(&tmp);
    return res;
}

int32_t aoc_query_chrome_db_version(const uint8_t *db_path, int64_t db_path_len) {
    char path[PATH_MAX];
    if (!copy_to_cstr(db_path, db_path_len, path, sizeof(path))) {
        return -EINVAL;
    }
    TempDbCopy tmp;
    if (!stage_db_copy(path, &tmp)) {
        return -EIO;
    }

    sqlite3 *db = NULL;
    int32_t ver = 0;
    if (sqlite3_open_v2(tmp.db, &db, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK) {
        ver = -EIO;
        goto done;
    }
    const char *sql = "SELECT value FROM meta WHERE key = 'version' LIMIT 1";
    sqlite3_stmt *stmt = NULL;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        if (sqlite3_step(stmt) == SQLITE_ROW) {
            ver = sqlite3_column_int(stmt, 0);
        }
        sqlite3_finalize(stmt);
    }

done:
    if (db) sqlite3_close(db);
    cleanup_db_copy(&tmp);
    return ver;
}

/* Minimal libsecret ABI structs (stable GLib/libsecret-1 ABI) for dlopen lookup. */
typedef struct {
    const char *name;
    int type;
} MinimalSecretSchemaAttribute;

typedef struct {
    const char *name;
    int flags;
    MinimalSecretSchemaAttribute attributes[32];
    int reserved;
    void *reserved1;
    void *reserved2;
    void *reserved3;
    void *reserved4;
    void *reserved5;
    void *reserved6;
    void *reserved7;
} MinimalSecretSchema;

typedef char *(*secret_lookup_fn)(const MinimalSecretSchema *schema, void *cancellable, void **error, ...);
typedef void (*secret_free_fn)(char *password);

int64_t aoc_get_keyring_secret(
    const uint8_t *app, int64_t app_len,
    uint8_t *out, int64_t cap
) {
    char app_str[128];
    if (!copy_to_cstr(app, app_len, app_str, sizeof(app_str)) || !out || cap <= 0) {
        return -EINVAL;
    }
    void *handle = dlopen("libsecret-1.so.0", RTLD_LAZY | RTLD_LOCAL);
    if (!handle) {
        return 0;
    }
    secret_lookup_fn lookup_fn = NULL;
    secret_free_fn free_fn = NULL;
    *(void **)(&lookup_fn) = dlsym(handle, "secret_password_lookup_sync");
    *(void **)(&free_fn) = dlsym(handle, "secret_password_free");
    if (!lookup_fn || !free_fn) {
        dlclose(handle);
        return 0;
    }

    /* SECRET_SCHEMA_DONT_MATCH_NAME = 2, SECRET_SCHEMA_ATTRIBUTE_STRING = 0 */
    MinimalSecretSchema schema;
    memset(&schema, 0, sizeof(schema));
    schema.name = "chrome_libsecret_os_crypt_password_v2";
    schema.flags = 2;
    schema.attributes[0].name = "application";
    schema.attributes[0].type = 0;

    void *err = NULL;
    char *pw = lookup_fn(&schema, NULL, &err, "application", app_str, (char *)NULL);
    int64_t res = 0;
    if (pw) {
        size_t n = strlen(pw);
        if ((int64_t)n <= cap) {
            memcpy(out, pw, n);
            res = (int64_t)n;
        } else {
            res = -ENOBUFS;
        }
        free_fn(pw);
    }
    dlclose(handle);
    return res;
}

static int mkdir_p_private(const char *dir) {
    char buf[PATH_MAX];
    size_t len = strlen(dir);
    if (len == 0 || len >= sizeof(buf)) {
        return -EINVAL;
    }
    memcpy(buf, dir, len + 1);
    for (char *p = buf + 1; *p; p++) {
        if (*p == '/') {
            *p = '\0';
            if (mkdir(buf, 0700) != 0 && errno != EEXIST) {
                return -errno;
            }
            *p = '/';
        }
    }
    if (mkdir(buf, 0700) != 0 && errno != EEXIST) {
        return -errno;
    }
    return 0;
}

int32_t aoc_write_secret_file(
    const uint8_t *path, int64_t path_len,
    const uint8_t *data, int64_t data_len
) {
    char dst[PATH_MAX];
    if (!copy_to_cstr(path, path_len, dst, sizeof(dst)) || !data || data_len < 0) {
        return -EINVAL;
    }
    char parent[PATH_MAX];
    snprintf(parent, sizeof(parent), "%s", dst);
    char *slash = strrchr(parent, '/');
    if (slash && slash != parent) {
        *slash = '\0';
        int rc = mkdir_p_private(parent);
        if (rc != 0) {
            return rc;
        }
    }

    char tmp_path[PATH_MAX];
    int n = snprintf(tmp_path, sizeof(tmp_path), "%s.tmp.%ld", dst, (long)getpid());
    if (n <= 0 || (size_t)n >= sizeof(tmp_path)) {
        return -ENAMETOOLONG;
    }
    int fd = open(tmp_path, O_CREAT | O_WRONLY | O_TRUNC, 0600);
    if (fd < 0) {
        return -errno;
    }
    (void)fchmod(fd, 0600);
    int64_t off = 0;
    while (off < data_len) {
        ssize_t w = write(fd, data + off, (size_t)(data_len - off));
        if (w <= 0) {
            int e = errno ? -errno : -EIO;
            close(fd);
            unlink(tmp_path);
            return e;
        }
        off += w;
    }
    if (close(fd) != 0) {
        int e = -errno;
        unlink(tmp_path);
        return e;
    }
    if (rename(tmp_path, dst) != 0) {
        int e = -errno;
        unlink(tmp_path);
        return e;
    }
    return 0;
}
