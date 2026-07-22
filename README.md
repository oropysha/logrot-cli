# logrot-cli

Size based rotation for nginx access logs. A file at or above the limit is
gzipped into a timestamped archive, truncated in place, and the old archives
are pruned down to the retention count.

```sh
python logrot.py --dir /var/log/nginx --max-bytes 10M --keep 7
```

`--max-bytes` takes plain bytes or a `k`, `m`, `g` suffix. Add `--dry-run` to
print the archive names without touching any file, and `--pattern` to choose
which logs are considered.

Tests use the standard library alone:

```sh
python -m unittest discover -s tests
```

Source: https://github.com/oropysha/logrot-cli
