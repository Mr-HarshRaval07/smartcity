"""Checks, cleans and stores uploaded photos."""

import io
import uuid
from contextlib import contextmanager

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageDraw, ImageOps
from rest_framework.exceptions import ValidationError

MAX_PHOTOS = 3
MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000
MAX_SIDE = 2000


def clean(upload):
    """Return safe JPEG bytes, or refuse the file.

    The picture is decoded and copied onto a blank one, so nothing but its pixels
    survives: no location, no camera details, no hidden content.
    """
    if upload.size > MAX_BYTES:
        raise ValidationError({"photos": ["Each photo must be 5 MB or smaller."]})
    try:
        with Image.open(upload, formats=["JPEG", "PNG"]) as image:
            # The size comes from the header, so huge images are refused before decoding.
            if image.width * image.height > MAX_PIXELS:
                raise ValidationError({"photos": ["Each photo must be 25 megapixels or smaller."]})
            # Shrink before anything else copies it. At full size, one photo could use up the
            # memory of a small host. draft() makes a JPEG decode close to the needed size.
            image.draft("RGB", (MAX_SIDE, MAX_SIDE))
            image.load()
            simple = image.mode in ("RGB", "RGBA", "L") and "transparency" not in image.info
            picture = image if simple else image.convert("RGBA")
            picture.thumbnail((MAX_SIDE, MAX_SIDE))
            picture = ImageOps.exif_transpose(picture).convert("RGBA")
    except ValidationError:
        raise
    except Exception as error:  # Pillow raises many kinds of error for damaged files.
        raise ValidationError({"photos": ["Photos must be JPG or PNG images."]}) from error
    plain = Image.new("RGB", picture.size, "white")
    plain.paste(picture, mask=picture.getchannel("A"))
    output = io.BytesIO()
    plain.save(output, "JPEG", quality=85)
    return output.getvalue()


def demo_picture():
    plain = Image.new("RGB", (800, 600), "#475569")
    ImageDraw.Draw(plain).text((400, 300), "Demo photo", "white", anchor="mm", font_size=64)
    output = io.BytesIO()
    plain.save(output, "JPEG", quality=85)
    return output.getvalue()


def clean_all(uploads, *, required=False):
    if required and not uploads:
        raise ValidationError({"photos": ["Add at least one photo."]})
    if len(uploads) > MAX_PHOTOS:
        raise ValidationError({"photos": [f"Add at most {MAX_PHOTOS} photos."]})
    return [clean(upload) for upload in uploads]


@contextmanager
def stored(pictures):
    """Store pictures and give back their keys. Removes them if the block fails.

    Wrap this around the database transaction, so a failed commit is covered too.
    """
    keys = []
    try:
        for picture in pictures:
            key = f"photos/{uuid.uuid4().hex}.jpg"
            keys.append(key)
            default_storage.save(key, ContentFile(picture))
        yield list(zip(keys, map(len, pictures), strict=True))
    except BaseException:
        for key in keys:
            default_storage.delete(key)
        raise
