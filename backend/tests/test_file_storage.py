import asyncio
import hashlib
import io
import stat
from uuid import uuid4

import pytest
from fastapi import UploadFile

import app.services.ingestion.file_storage as storage
from app.services.ingestion.file_storage import (
    EmptyFileError,
    FileTooLargeError,
    InvalidStorageKeyError,
    UnsupportedFileTypeError,
    delete_stored_file,
    get_stored_file_path,
    save_upload_file,
)


def make_upload(filename: str, content: bytes) -> UploadFile:
    return UploadFile(
        file=io.BytesIO(content),
        filename=filename,
    )


def test_save_csv_streams_file_and_calculates_sha256(tmp_path):
    business_id = uuid4()
    content = b"sku,product_name,selling_price\nP001,Milk,50.00\n"

    result = asyncio.run(
        save_upload_file(
            make_upload("products.csv", content),
            business_id,
            tmp_path,
        )
    )

    saved_path = get_stored_file_path(
        business_id,
        result.storage_key,
        tmp_path,
    )

    assert saved_path.is_file()
    assert saved_path.read_bytes() == content
    assert result.original_filename == "products.csv"
    assert result.file_size_bytes == len(content)
    assert result.file_sha256 == hashlib.sha256(content).hexdigest()
    assert stat.S_IMODE(saved_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(saved_path.parent.stat().st_mode) == 0o700


def test_sanitizes_browser_supplied_windows_path(tmp_path):
    business_id = uuid4()

    result = asyncio.run(
        save_upload_file(
            make_upload(r"C:\fakepath\inventory.csv", b"sku,quantity\nP1,5\n"),
            business_id,
            tmp_path,
        )
    )

    assert result.original_filename == "inventory.csv"
    assert len(result.storage_key.split("/")) == 2


def test_rejects_unsupported_file_extension(tmp_path):
    with pytest.raises(UnsupportedFileTypeError):
        asyncio.run(
            save_upload_file(
                make_upload("legacy.xls", b"not supported"),
                uuid4(),
                tmp_path,
            )
        )

    assert list(tmp_path.iterdir()) == []


def test_rejects_empty_file_and_removes_partial_file(tmp_path):
    business_id = uuid4()

    with pytest.raises(EmptyFileError):
        asyncio.run(
            save_upload_file(
                make_upload("empty.csv", b""),
                business_id,
                tmp_path,
            )
        )

    business_directory = tmp_path / str(business_id)
    assert list(business_directory.iterdir()) == []


def test_rejects_oversized_file_and_removes_partial_file(tmp_path, monkeypatch):
    business_id = uuid4()
    monkeypatch.setattr(storage, "MAX_UPLOAD_BYTES", 4)

    with pytest.raises(FileTooLargeError):
        asyncio.run(
            save_upload_file(
                make_upload("large.csv", b"12345"),
                business_id,
                tmp_path,
            )
        )

    business_directory = tmp_path / str(business_id)
    assert list(business_directory.iterdir()) == []


def test_storage_key_cannot_be_used_by_another_business(tmp_path):
    owner_business_id = uuid4()
    other_business_id = uuid4()

    result = asyncio.run(
        save_upload_file(
            make_upload("sales.csv", b"transaction_id,net_amount\nT1,100\n"),
            owner_business_id,
            tmp_path,
        )
    )

    with pytest.raises(InvalidStorageKeyError):
        get_stored_file_path(
            other_business_id,
            result.storage_key,
            tmp_path,
        )


def test_rejects_path_traversal_storage_key(tmp_path):
    with pytest.raises(InvalidStorageKeyError):
        get_stored_file_path(
            uuid4(),
            "../../outside.csv",
            tmp_path,
        )


def test_delete_removes_only_the_business_file(tmp_path):
    business_id = uuid4()

    result = asyncio.run(
        save_upload_file(
            make_upload("feedback.csv", b"feedback_id,rating\nF1,5\n"),
            business_id,
            tmp_path,
        )
    )

    saved_path = get_stored_file_path(
        business_id,
        result.storage_key,
        tmp_path,
    )
    assert saved_path.exists()

    assert delete_stored_file(
        business_id,
        result.storage_key,
        tmp_path,
    ) is True

    assert not saved_path.exists()

    assert delete_stored_file(
        business_id,
        result.storage_key,
        tmp_path,
    ) is False
