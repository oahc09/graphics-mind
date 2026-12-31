"""Content-addressed image packs. ZIP member names are digests, never extraction paths."""
from hashlib import sha256
from pathlib import Path
from zipfile import BadZipFile, ZipFile, ZipInfo


def write(path, objects):
    with ZipFile(path, "x") as archive:
        for key, data in sorted(objects.items()):
            if sha256(data).hexdigest() != key:
                raise ValueError(f"二进制资源摘要不匹配 {key}")
            archive.writestr(ZipInfo(key), data)


def read(path):
    result = {}
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(path.parent.resolve()):
            raise ValueError("资源路径异常")
        with ZipFile(path) as archive:
            for entry in archive.infolist():
                key = entry.filename
                if entry.compress_type != 0 or key in result or entry.file_size > 64 * 1024 * 1024:
                    raise ValueError(f"资源格式错误 {key}")
                raw = archive.read(entry)
                if sha256(raw).hexdigest() != key:
                    raise ValueError(f"资源摘要异常 {key}")
                result[key] = raw
    except BadZipFile as exc:
        raise ValueError(f"资源包损坏 {Path(path).name}") from exc
    return result
