"""PDF security: protect (password + permissions), unlock, remove password.
Visual signature handled by edit.add_signature (NOT a certified digital signature)."""
from __future__ import annotations
from pathlib import Path
import secrets
import pikepdf
from .common import PdfError


def _permissions(opts: dict | None):
    """UI-friendly keys -> pikepdf Permissions kwargs."""
    allow = dict(print_lowres=True, print_highres=True,
                 modify_assembly=True, modify_form=True, modify_other=True,
                 modify_annotation=True, extract=True, accessibility=True)
    if opts:
        for k, v in opts.items():
            v = bool(v)
            if k == "print":
                allow["print_lowres"] = allow["print_highres"] = v
            elif k == "modify":
                allow["modify_assembly"] = allow["modify_form"] = allow["modify_other"] = v
            elif k in ("copy", "extract"):
                allow["extract"] = v
            elif k in ("annotate", "annotations"):
                allow["modify_annotation"] = v
            elif k in ("forms", "fill_forms"):
                allow["modify_form"] = v
            elif k == "accessibility":
                allow["accessibility"] = v
            else:
                raise PdfError(f"unknown permission key: {k}")
    return pikepdf.Permissions(**allow)


def protect_pdf(src: Path, out: Path, user_password: str,
                owner_password: str | None = None, permissions: dict | None = None) -> dict:
    if not user_password:
        raise PdfError("a password is required to protect a PDF")
    pdf = pikepdf.open(str(src))
    # a random owner password keeps the user password as the only "reader" key
    owner = owner_password or secrets.token_urlsafe(24)
    pdf.save(str(out),
             encryption=pikepdf.Encryption(owner=owner,
                                           user=user_password,
                                           allow=_permissions(permissions),
                                           R=6))
    pdf.close()
    return {"protected": True, "aes": True, "key_size": 256,
            "owner_password_random": owner_password is None}


def unlock_pdf(src: Path, out: Path, password: str) -> dict:
    try:
        pdf = pikepdf.open(str(src), password=password)
    except pikepdf.PasswordError:
        raise PdfError("wrong or missing password")
    pdf.save(str(out))  # unencrypted
    pdf.close()
    return {"unlocked": True}


def get_encryption_info(src: Path) -> dict:
    try:
        pdf = pikepdf.open(str(src))
        info = {"encrypted": bool(pdf.is_encrypted)}
        pdf.close()
        return info
    except pikepdf.PasswordError:
        return {"encrypted": True}
    except Exception:
        return {"encrypted": False}
