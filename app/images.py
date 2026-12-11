"""Decode and re-encode uploads, discard EXIF/location metadata and reject oversized images."""
import base64
import binascii
from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import HTTPException


def normalize(image, mime):
    try:
        raw=base64.b64decode(image,validate=True)
        if len(raw)>2_000_000:
            raise ValueError('size')
        with Image.open(BytesIO(raw)) as img:
            expected={'image/jpeg':'JPEG','image/png':'PNG','image/webp':'WEBP'}[mime]
            if img.format!=expected or img.width*img.height>12_000_000 or getattr(img,'n_frames',1)!=1:
                raise ValueError('format')
            img=ImageOps.exif_transpose(img).convert('RGB')
            img.thumbnail((1280,1280))
            out=BytesIO(); img.save(out,'JPEG',quality=84,optimize=True)
            if out.tell()>2_000_000: raise ValueError('encoded size')
            return out.getvalue()
    except (ValueError, KeyError, binascii.Error, UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(400,'Choose a valid JPEG, PNG or WebP under 2 MB and 12 megapixels.') from None
