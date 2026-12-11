/* Observe stored words and both upstream serializers through three Jansson loaders. */
#include "jansson.h"
#include <inttypes.h>
#include <locale.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    if (argc != 2 || !setlocale(LC_ALL, "")) return 2;
    FILE *input = fopen(argv[1], "rb");
    if (!input) return 2;
    char text[4096];
    size_t length = fread(text, 1, sizeof text - 1, input);
    if (ferror(input) || !feof(input)) { fclose(input); return 2; }
    text[length] = '\0';
    json_object_seed(1);
    const char *names[] = {"file", "string", "buffer"};
    for (unsigned i = 0; i < 3; ++i) {
        json_error_t error;
        json_t *doc;
        if (i == 0) {
            rewind(input);
            doc = json_loadf(input, 0, &error);
        } else if (i == 1) {
            doc = json_loads(text, 0, &error);
        } else {
            doc = json_loadb(text, length, 0, &error);
        }
        if (!doc) {
            enum json_error_code code = json_error_code(&error);
            const char *reason = "OTHER";
            if (code == json_error_numeric_overflow) reason = "OVERFLOW";
            if (code == json_error_invalid_syntax || code == json_error_premature_end_of_input ||
                code == json_error_end_of_input_expected) reason = "SYNTAX";
            printf("LOAD %s ERROR %s %d %s\n", names[i], reason, error.position, error.text);
            continue;
        }
        json_t *v = json_object_get(doc, "v");
        if (!json_is_real(v)) { json_decref(doc); fclose(input); return 3; }
        double x = json_real_value(v);
        uint64_t bits;
        _Static_assert(sizeof bits == sizeof x, "requires binary64");
        memcpy(&bits, &x, sizeof bits);
        printf("LOAD %s OK %016" PRIx64 "\n", names[i], bits);
        size_t flags = JSON_REAL_PRECISION(17) | JSON_COMPACT;
        char *string = json_dumps(doc, flags);
        if (!string) { json_decref(doc); fclose(input); return 4; }
        printf("STRING %s %s\n", names[i], string);
        free(string); /* default Jansson allocation functions are in use */
        printf("FILE %s ", names[i]);
        if (json_dumpf(doc, stdout, flags) < 0) { json_decref(doc); fclose(input); return 4; }
        putchar('\n');
        json_decref(doc);
    }
    fclose(input);
    return ferror(stdout) ? 4 : 0;
}
