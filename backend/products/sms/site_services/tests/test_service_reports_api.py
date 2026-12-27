"""
SERVICE REPORTS, step 2 (the owner, 2026-12-08): the endpoints, their
permissions, the CHECKED DOWNLOAD of photos and signatures (Q48), and the
public SIGN LINK.

`sms/appointment-reports/` (the old Site Services reports keep
`service-reports/`) lists and writes one; `<id>/` reads and edits a draft;
`<id>/photos/`, `<id>/sign/`, `<id>/sign-link/`, `<id>/reopen/`; `<id>/files/...`
is the only way to see a photo or signature. `public/appointment-report/<token>/`
is the customer's link, signed in as nobody.

Pinned: each permission (403); another dealership's report and its files are a
404; a file is sent with no public address, as a picture never a page, and in
production through `X-Accel-Redirect`; a signature is a PNG or JPEG data URL;
the sign link is shown only to who may sign, opens its one report, signs it,
completes the visit and dies; nothing in a record is a /media/ address.
"""

from __future__ import annotations

import base64
import json

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization
from core.permissions.models import Permission, Role, RolePermission
from products.sms.site_services.tests.test_appointments_api import (  # noqa: F401 -- fixtures
    _make,
    _move,
    world,
)
from products.sms.site_services.tests.test_requests_api import _as

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

REPORT_PERMISSIONS = [
    "sms.service_report.view",
    "sms.service_report.create",
    "sms.service_report.update",
    "sms.service_report.sign",
    "sms.service_report.reopen",
]
PNG = b"\x89PNG\r\n\x1a\n-a-signature"
SIGNATURE = "data:image/png;base64," + base64.b64encode(PNG).decode()


@pytest.fixture
def sr(world):  # noqa: F811
    """
    The appointment API tests' world, its roles widened: the scheduler holds
    every report permission, the technician all but `reopen`, the viewer only
    `view`. Dealer B's coordinator (a scheduler) is the other dealership.
    """

    def give(role_name, codes):
        role = Role.objects.get(name=role_name, app_id="sms", organization_id__isnull=False)
        for code in codes:
            RolePermission.objects.get_or_create(
                role=role, permission=Permission.objects.get(code=code)
            )

    give("Scheduler", REPORT_PERMISSIONS)
    give("Technician", REPORT_PERMISSIONS[:4])
    give("Visit viewer", ["sms.service_report.view"])
    appointment = _make(world, lines=("cleaning", "filter")).json()
    assert _move(world, world["tech_a"], appointment["id"], "IN_PROGRESS").status_code == 200
    base = world["sa"].replace("/appointments", "/appointment-reports")
    org = Organization.objects.get(slug="requests-api-org")
    org.provisioned_at = timezone.now()
    org.save(update_fields=["provisioned_at"])
    return {**world, "appointment": appointment, "sr": base, "org": org}


def _write(sr, user=None):
    return _as(user or sr["tech_a"]).post(
        f"{sr['sr']}/", {"appointment_id": sr["appointment"]["id"]}, format="json"
    )


def _sign(sr, report_id, signer, user=None, **extra):
    body = {"signer": signer, "signature": SIGNATURE, **extra}
    return _as(user or sr["tech_a"]).post(f"{sr['sr']}/{report_id}/sign/", body, format="json")


def _signed_by_technician(sr):
    report = _write(sr).json()
    assert _sign(sr, report["id"], "technician").status_code == 200
    return report


class TestTheReport:
    def test_written_edited_and_signed_which_completes_the_visit(self, sr):
        made = _write(sr)
        assert made.status_code == status.HTTP_201_CREATED, made.json()
        report = made.json()
        assert report["sr_no"].startswith("SR/DLA/")
        assert [line["item_name"] for line in report["items"]] == [
            "Membrane cleaning",
            "Filter replacement",
            "Filter cartridge",
        ]
        url = f"{sr['sr']}/{report['id']}/"
        edited = _as(sr["tech_a"]).patch(url, {"findings": "Fouled"}, format="json")
        assert edited.json()["findings"] == "Fouled"

        assert _sign(sr, report["id"], "technician").json()["technician_signature"]
        signed = _sign(sr, report["id"], "customer", customer_name="Priya").json()
        assert (signed["status"], signed["customer_name"]) == ("SIGNED", "Priya")
        visit = _as(sr["tech_a"]).get(f"{sr['sa']}/{sr['appointment']['id']}/").json()
        assert visit["status"] == "COMPLETED"

        # A visit is completed only by its report; taken back only by reopening it.
        reopened = _as(sr["coord_a"]).post(
            f"{url}reopen/", {"reason": "Wrong part"}, format="json"
        )
        assert reopened.json()["status"] == "DRAFT"
        # Not even by somebody who may edit the visit.
        by_hand = _move(sr, sr["coord_a"], sr["appointment"]["id"], "COMPLETED")
        assert by_hand.status_code == status.HTTP_409_CONFLICT

    def test_the_appointment_names_its_report_and_lines_pick_from_items(self, sr):
        visit = f"{sr['sa']}/{sr['appointment']['id']}/"
        assert _as(sr["tech_a"]).get(visit).json()["report"] is None
        report = _write(sr).json()
        assert _as(sr["tech_a"]).get(visit).json()["report"] == {
            "id": report["id"],
            "sr_no": report["sr_no"],
            "status": "DRAFT",
        }
        items = _as(sr["viewer_a"]).get(f"{sr['sr']}/choices/item/").json()
        assert "Membrane cleaning" in {row["name"] for row in items}
        assert APIClient().get(f"{sr['sr']}/choices/item/").status_code in (401, 403)

    def test_each_action_needs_its_permission(self, sr):
        viewer, tech = sr["viewer_a"], sr["tech_a"]
        assert _write(sr, user=viewer).status_code == status.HTTP_403_FORBIDDEN
        report = _write(sr).json()
        url = f"{sr['sr']}/{report['id']}/"
        assert _as(viewer).get(url).status_code == 200
        assert _as(viewer).patch(url, {"remarks": "x"}, format="json").status_code == 403
        assert _sign(sr, report["id"], "technician", user=viewer).status_code == 403
        assert _as(viewer).post(f"{url}sign-link/").status_code == 403
        # The technician may not reopen.
        assert _as(tech).post(f"{url}reopen/", {"reason": "x"}, format="json").status_code == 403

    def test_another_dealership_sees_nothing(self, sr):
        report = _signed_by_technician(sr)
        other = sr["coord_b"]
        url = f"{sr['sr']}/{report['id']}/"
        assert _as(other).get(url).status_code == status.HTTP_404_NOT_FOUND
        assert _as(other).get(f"{url}files/technician-signature/").status_code == 404
        assert report["id"] not in [r["id"] for r in _as(other).get(f"{sr['sr']}/").json()]


class TestTheFiles:
    def test_a_signature_is_sent_checked_as_a_picture_with_no_address(self, sr):
        report = _as(sr["tech_a"]).get(f"{sr['sr']}/{_signed_by_technician(sr)['id']}/").json()
        url = report["technician_signature"]["url"]
        assert url.startswith("/api/v1/orgs/") and "/files/technician-signature/" in url
        assert "/media/" not in json.dumps(report)

        sent = _as(sr["viewer_a"]).get(url)
        assert sent.status_code == 200
        assert b"".join(sent.streaming_content) == PNG
        assert sent["Content-Type"] == "image/png"
        assert sent["X-Content-Type-Options"] == "nosniff"
        assert "sandbox" in sent["Content-Security-Policy"]
        assert sent["Cache-Control"] == "private, no-store"
        # Not signed in: nothing.
        assert APIClient().get(url).status_code in (401, 403)

    def test_production_hands_the_bytes_to_nginx(self, sr, settings):
        settings.PRIVATE_FILES_ACCEL_PREFIX = "/_private/"
        report = _signed_by_technician(sr)
        sent = _as(sr["tech_a"]).get(f"{sr['sr']}/{report['id']}/files/technician-signature/")
        assert sent.status_code == 200
        assert sent["X-Accel-Redirect"].startswith(
            f"/_private/{TEST_TENANT_ALIAS}/service-reports/{report['id']}/"
        )
        assert sent.content == b""

    def test_a_signature_is_a_png_or_jpeg(self, sr):
        report = _write(sr).json()
        svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg/>").decode()
        # PNG bytes in an SVG wrapper: only the data-URL check can catch this one.
        wrapped = "data:image/svg+xml;base64," + base64.b64encode(PNG).decode()
        for bad in (svg, wrapped, "data:image/png;base64,not base64!", "hello"):
            refused = _as(sr["tech_a"]).post(
                f"{sr['sr']}/{report['id']}/sign/",
                {"signer": "technician", "signature": bad},
                format="json",
            )
            assert refused.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, bad
        # PNG bytes the data URL promised, but a page inside: the services refuse it.
        page = "data:image/png;base64," + base64.b64encode(b"<html></html>").decode()
        refused = _as(sr["tech_a"]).post(
            f"{sr['sr']}/{report['id']}/sign/",
            {"signer": "technician", "signature": page},
            format="json",
        )
        assert refused.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_photos_come_and_go_and_only_pictures(self, sr):
        from django.core.files.uploadedfile import SimpleUploadedFile

        report = _write(sr).json()
        url = f"{sr['sr']}/{report['id']}/photos/"
        page = SimpleUploadedFile("photo.png", b"<html></html>", content_type="image/png")
        refused = _as(sr["tech_a"]).post(url, {"file": page}, format="multipart")
        assert refused.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        added = _as(sr["tech_a"]).post(
            url,
            {"file": SimpleUploadedFile("plant.png", PNG, content_type="image/png"),
             "caption": "Before"},
            format="multipart",
        )
        assert added.status_code == status.HTTP_201_CREATED, added.json()
        [photo] = added.json()["photos"]
        shown = _as(sr["viewer_a"]).get(photo["url"])
        assert b"".join(shown.streaming_content) == PNG
        gone = _as(sr["tech_a"]).delete(f"{url}{photo['id']}/")
        assert gone.status_code == status.HTTP_204_NO_CONTENT


class TestTheSignLink:
    def _public(self, sr, token, tail=""):
        public = sr["sr"].replace("/appointment-reports", "/public/appointment-report")
        return f"{public}/{token}/{tail}"

    def test_shown_to_who_may_sign_opens_its_report_signs_it_and_dies(self, sr):
        report = _signed_by_technician(sr)
        made = _as(sr["tech_a"]).post(f"{sr['sr']}/{report['id']}/sign-link/").json()
        link = made["sign_link"]["url"]
        assert f"/sign/{sr['org'].slug}/" in link
        token = link.rsplit("/", 1)[1]
        seen = _as(sr["viewer_a"]).get(f"{sr['sr']}/{report['id']}/").json()
        assert seen["sign_link"] is None  # the viewer may not sign

        anyone = APIClient()
        page = anyone.get(self._public(sr, token))
        assert page.status_code == 200, page.json()
        body = page.json()
        assert body["sr_no"] == report["sr_no"]
        assert body["visit"]["customer"] == "Narang Plastics"
        assert "history" not in body and "territory_id" not in body
        signature = anyone.get(self._public(sr, token, "files/technician-signature/"))
        assert b"".join(signature.streaming_content) == PNG

        signed = anyone.post(
            self._public(sr, token, "sign/"),
            {"customer_name": "Priya", "signature": SIGNATURE},
            format="json",
        )
        assert signed.status_code == 200, signed.json()
        visit = _as(sr["tech_a"]).get(f"{sr['sa']}/{sr['appointment']['id']}/").json()
        assert visit["status"] == "COMPLETED"
        record = _as(sr["tech_a"]).get(f"{sr['sr']}/{report['id']}/").json()
        assert record["customer_signed_via"] == "LINK"
        # Used: gone, and its files with it.
        assert anyone.get(self._public(sr, token)).status_code == 404
        gone = anyone.get(self._public(sr, token, "files/technician-signature/"))
        assert gone.status_code == 404

    def test_a_wrong_link_or_organisation_is_not_found(self, sr):
        report = _signed_by_technician(sr)
        made = _as(sr["tech_a"]).post(f"{sr['sr']}/{report['id']}/sign-link/").json()
        token = made["sign_link"]["url"].rsplit("/", 1)[1]
        anyone = APIClient()
        import uuid

        assert anyone.get(self._public(sr, uuid.uuid4())).status_code == 404
        elsewhere = self._public(sr, token).replace(sr["org"].slug, "no-such-org")
        assert anyone.get(elsewhere).status_code == 404


class TestWhoSeesAndSigns:
    """
    The owner, 2026-12-09: a report is seen like its visit; only its technician
    signs; the sign link is sent by the technician or somebody above them. The
    record's `you` says which, so the screen greys the rest.
    """

    def test_seen_like_its_visit_and_signed_only_by_its_technician(self, sr):
        report = _write(sr).json()
        url = f"{sr['sr']}/{report['id']}/"
        assert report["you"] == {"sign": True, "send_sign_link": True}

        # Another Engineer at the branch below: not the visit's, not above it.
        stranger = sr["tech_branch"]
        assert _as(stranger).get(url).status_code == status.HTTP_404_NOT_FOUND
        assert report["id"] not in [r["id"] for r in _as(stranger).get(f"{sr['sr']}/").json()]

        # Who booked it sees it and holds `sign`, but did not do the visit.
        coord = sr["coord_a"]
        assert _as(coord).get(url).json()["you"] == {"sign": False, "send_sign_link": False}
        assert _sign(sr, report["id"], "technician", user=coord).status_code == 403
        assert _sign(sr, report["id"], "technician").status_code == 200
        assert _as(coord).post(f"{url}sign-link/").status_code == 403
        assert _sign(sr, report["id"], "customer", user=coord, customer_name="P").status_code == 403

        # The Service Manager above the technician may send the link, not sign.
        role = Role.objects.get(name="Visit viewer", app_id="sms", organization_id__isnull=False)
        RolePermission.objects.create(
            role=role, permission=Permission.objects.get(code="sms.service_report.sign")
        )
        manager = sr["viewer_a"]
        assert _as(manager).get(url).json()["you"] == {"sign": False, "send_sign_link": True}
        made = _as(manager).post(f"{url}sign-link/")
        assert made.status_code == 200, made.json()
        assert made.json()["sign_link"]["url"]
        assert _as(coord).get(url).json()["sign_link"] is None


def _upload(name: str, data: bytes):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, data, content_type="image/png")


def _real_png(width=120, height=40) -> bytes:
    """A picture Pillow can open (the test PNG above is only PNG-looking bytes)."""
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (20, 40, 160)).save(buffer, format="PNG")
    return buffer.getvalue()


class TestThePdf:
    """
    The owner, 2026-12-09: View PDF and Download PDF. Built in memory on each
    request and never saved; the same checks as the report's files.
    """

    def test_built_for_who_may_see_the_report_with_its_pictures(self, sr):
        report = _write(sr).json()
        url = f"{sr['sr']}/{report['id']}/"
        # A person's text is escaped: markup in a finding cannot break the PDF.
        texts = {"findings": "<b>Fouled</b> & 5 < 6", "remarks": "]]>"}
        assert _as(sr["tech_a"]).patch(url, texts, format="json").status_code == 200
        photo = _as(sr["tech_a"]).post(
            f"{url}photos/",
            {"file": _upload("before.png", _real_png(400, 300)), "caption": "Before <i>"},
            format="multipart",
        )
        assert photo.status_code == status.HTTP_201_CREATED, photo.json()
        # Signed last: adding a photo clears the technician's signature.
        png = "data:image/png;base64," + base64.b64encode(_real_png()).decode()
        assert _sign(sr, report["id"], "technician", signature=png).status_code == 200

        for person in (sr["tech_a"], sr["coord_a"], sr["viewer_a"]):
            response = _as(person).get(f"{url}pdf/")
            assert response.status_code == 200
            body = b"".join(response.streaming_content) if response.streaming else response.content
            assert body.startswith(b"%PDF-")
            assert response["Content-Type"] == "application/pdf"
            assert response["Cache-Control"] == "private, no-store"
            assert response["Content-Disposition"] == (
                f'attachment; filename="{report["sr_no"].replace("/", "-")}.pdf"'
            )
            # Both pictures went into the PDF, as images.
            assert body.count(b"/Subtype /Image") >= 2

    def test_nobody_else_and_nothing_saved(self, sr, settings):
        report = _write(sr).json()
        url = f"{sr['sr']}/{report['id']}/pdf/"
        assert _as(sr["tech_branch"]).get(url).status_code == status.HTTP_404_NOT_FOUND
        assert _as(sr["coord_b"]).get(url).status_code == status.HTTP_404_NOT_FOUND
        assert APIClient().get(url).status_code in (401, 403)

        import pathlib

        def files() -> set:
            roots = (settings.PRIVATE_MEDIA_ROOT, settings.MEDIA_ROOT)
            return {p for root in roots for p in pathlib.Path(root).rglob("*") if p.is_file()}

        before = files()
        assert _as(sr["tech_a"]).get(url).status_code == 200
        assert files() == before
