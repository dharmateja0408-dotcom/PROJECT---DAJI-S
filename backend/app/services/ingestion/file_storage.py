from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import UUID

from fastapi import UploadFile

from app.core.config import settings
from app.db.models.import_batch import MAX_UPLOAD_BYTES


CHUNK_SIZE = 1024 * 1024
ALLOWED_EXTENSIONS = {".csv", ".xlsx"}


class FileStorageError(Exception):
    """Base exception for private upload storage."""


class UnsupportedFileTypeError(FileStorageError):
    """Raised when a filename has an unsupported extension."""


class FileTooLargeError(FileStorageError):
    """Raised when an upload exceeds the configured size limit."""


class EmptyFileError(FileStorageError):
    """Raised when an upload contains no data."""


class InvalidStorageKeyError(FileStorageError):
    """Raised when a storage key is invalid or outside its business."""


@dataclass(frozen=True)
class StoredUpload:
    storage_key: str
    original_filename: str
    file_size_bytes: int
    file_sha256: str


def _normalize_filename(filename: str | None) -> tuple[str, str]:
    if not filename:
        raise UnsupportedFileTypeError("A filename is required.")

    # Remove browser-supplied paths and control characters.
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(character for character in name if character.isprintable())
    name = name.strip()

    if not name:
        raise UnsupportedFileTypeError("A valid filename is required.")

    original_suffix = Path(name).suffix
    extension = original_suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError(
            "Only CSV and XLSX files are supported."
        )

    stem = name[:-len(original_suffix)]
    if not stem.strip().strip("."):
        raise UnsupportedFileTypeError("A valid filename is required.")

    # Keep the extension while respecting the database's 255-character limit.
    max_stem_length = 255 - len(original_suffix)
    name = stem[:max_stem_length] + original_suffix

    return name, extension


def _prepare_business_directory(
    storage_root: Path,
    business_id: UUID,
) -> tuple[Path, Path]:
    try:
        storage_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        storage_root.chmod(0o700)
        root = storage_root.resolve(strict=True)

        business_directory = root / str(business_id)
        business_directory.mkdir(mode=0o700, exist_ok=True)

        resolved_business_directory = business_directory.resolve(strict=True)

        if not resolved_business_directory.is_relative_to(root):
            raise FileStorageError("Invalid private storage directory.")

        resolved_business_directory.chmod(0o700)
        return root, resolved_business_directory

    except FileStorageError:
        raise
    except OSError as exc:
        raise FileStorageError(
            "Could not prepare private upload storage."
        ) from exc


async def save_upload_file(
    upload: UploadFile,
    business_id: UUID,
    storage_root: Path | None = None,
) -> StoredUpload:
    """
    Stream an uploaded CSV/XLSX file into private business-scoped storage.

    The original filename is metadata only. The disk filename is generated
    by the server and cannot be selected by the client.
    """
    try:
        business_id = UUID(str(business_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise InvalidStorageKeyError("Invalid business identifier.") from exc

    original_filename, extension = _normalize_filename(upload.filename)

    configured_root = Path(
        storage_root if storage_root is not None else settings.UPLOAD_STORAGE_DIR
    )

    _, business_directory = _prepare_business_directory(
        configured_root,
        business_id,
    )

    generated_name = f"{uuid.uuid4()}{extension}"
    destination = business_directory / generated_name
    storage_key = f"{business_id}/{generated_name}"

    file_size = 0
    file_hash = hashlib.sha256()

    try:
        descriptor = os.open(
            destination,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )

        with os.fdopen(descriptor, "wb") as output:
            await upload.seek(0)

            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break

                next_size = file_size + len(chunk)
                if next_size > MAX_UPLOAD_BYTES:
                    raise FileTooLargeError(
                        "File exceeds the 20 MB upload limit."
                    )

                output.write(chunk)
                file_hash.update(chunk)
                file_size = next_size

            if file_size == 0:
                raise EmptyFileError("The uploaded file is empty.")

            output.flush()
            os.fsync(output.fileno())

        return StoredUpload(
            storage_key=storage_key,
            original_filename=original_filename,
            file_size_bytes=file_size,
            file_sha256=file_hash.hexdigest(),
        )

    except FileStorageError:
        destination.unlink(missing_ok=True)
        raise
    except OSError as exc:
        destination.unlink(missing_ok=True)
        raise FileStorageError("Could not store the uploaded file.") from exc
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def get_stored_file_path(
    business_id: UUID,
    storage_key: str,
    storage_root: Path | None = None,
) -> Path:
    """Resolve a storage key only when it belongs to the requested business."""
    try:
        business_id = UUID(str(business_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise InvalidStorageKeyError("Invalid business identifier.") from exc

    if not isinstance(storage_key, str) or "\\" in storage_key:
        raise InvalidStorageKeyError("Invalid storage key.")

    relative_path = PurePosixPath(storage_key)

    if (
        relative_path.is_absolute()
        or len(relative_path.parts) != 2
        or relative_path.as_posix() != storage_key
        or relative_path.parts[0] != str(business_id)
    ):
        raise InvalidStorageKeyError("Storage key does not belong to this business.")

    filename = relative_path.parts[1]
    extension = Path(filename).suffix

    if extension not in ALLOWED_EXTENSIONS:
        raise InvalidStorageKeyError("Invalid stored file extension.")

    try:
        generated_id = UUID(filename[:-len(extension)])
    except (ValueError, TypeError, AttributeError) as exc:
        raise InvalidStorageKeyError("Invalid stored filename.") from exc

    if f"{generated_id}{extension}" != filename:
        raise InvalidStorageKeyError("Invalid stored filename.")

    configured_root = Path(
        storage_root if storage_root is not None else settings.UPLOAD_STORAGE_DIR
    )
    root = configured_root.resolve(strict=False)
    candidate = (root / str(business_id) / filename).resolve(strict=False)

    if not candidate.is_relative_to(root):
        raise InvalidStorageKeyError("Storage path escapes the private directory.")

    return candidate


def delete_stored_file(
    business_id: UUID,
    storage_key: str,
    storage_root: Path | None = None,
) -> bool:
    """Delete a stored file after verifying its business-scoped storage key."""
    path = get_stored_file_path(business_id, storage_key, storage_root)

    try:
        if not path.exists():
            return False

        if not path.is_file():
            raise FileStorageError("Stored upload is not a regular file.")

        path.unlink()
        return True

    except FileStorageError:
        raise
    except OSError as exc:
        raise FileStorageError("Could not delete the stored upload.") from exc
