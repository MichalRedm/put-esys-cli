import unittest
from unittest.mock import MagicMock, patch

from put_esys.models.mail import EmailDetails
from put_esys.services.mail import MailClient, decode_mime_header


class TestMailMimeDecoding(unittest.TestCase):
    def test_decode_plain_ascii(self):
        self.assertEqual(decode_mime_header("Simple subject"), "Simple subject")

    def test_decode_utf8_single_word(self):
        # =?UTF-8?B?xZtjacSFZ2E=?= is "ściąga"
        raw = "=?UTF-8?B?xZtjacSFZ2E=?="
        self.assertEqual(decode_mime_header(raw), "ściąga")

    def test_decode_multi_chunk_rfc2047(self):
        # Two consecutive encoded words
        raw = "=?UTF-8?B?W1dJUnQgSUldIA==?= =?UTF-8?B?T2fFgm9zemVuaWU=?="
        decoded = decode_mime_header(raw)
        self.assertIn("[WIRt II]", decoded)
        self.assertIn("Ogłoszenie", decoded)

    def test_decode_empty(self):
        self.assertEqual(decode_mime_header(""), "")
        self.assertEqual(decode_mime_header(None), "")


class TestMailThreadingAndDrafts(unittest.TestCase):
    def setUp(self):
        self.client = MailClient("michal.redmer@student.put.poznan.pl", "secret")

    def test_build_message_sets_threading_headers(self):
        msg = self.client._build_message(
            to_address="prof@put.poznan.pl",
            subject="Re: Praca magisterska",
            body="Dzień dobry",
            in_reply_to="<orig-1@put.poznan.pl>",
            references="<root-0@put.poznan.pl> <orig-1@put.poznan.pl>",
        )
        self.assertEqual(msg["From"], "michal.redmer@student.put.poznan.pl")
        self.assertEqual(msg["To"], "prof@put.poznan.pl")
        self.assertEqual(msg["In-Reply-To"], "<orig-1@put.poznan.pl>")
        self.assertEqual(msg["References"], "<root-0@put.poznan.pl> <orig-1@put.poznan.pl>")
        self.assertIn("@student.put.poznan.pl", msg["Message-ID"])

    def test_save_draft_appends_with_draft_flag(self):
        mock_imap = MagicMock()
        mock_imap.append.return_value = ("OK", [b"Done"])

        with patch.object(self.client, "_connect_imap", return_value=mock_imap):
            self.client.save_draft(
                to_address="prof@put.poznan.pl",
                subject="Szkic",
                body="Treść szkicu",
            )

        mock_imap.append.assert_called_once()
        args = mock_imap.append.call_args[0]
        self.assertEqual(args[0], "Drafts")
        self.assertEqual(args[1], r"(\Draft)")
        self.assertIn(b"Subject:", args[3])
        mock_imap.logout.assert_called_once()

    def test_reply_email_chains_headers_deduplicates_re_and_quotes(self):
        orig = EmailDetails(
            id="42",
            subject="Re: Praca magisterska",
            from_="Jerzy Stefanowski <jerzy.stefanowski@cs.put.poznan.pl>",
            to="michal.redmer@student.put.poznan.pl",
            date="Tue, 17 Nov 2026 22:42:00 +0100",
            body="Pierwsza linia\nDruga linia",
            attachments=[],
            message_id="<msg-2@cs.put.poznan.pl>",
            in_reply_to="<msg-1@student.put.poznan.pl>",
            references="<msg-1@student.put.poznan.pl>",
        )

        with (
            patch.object(self.client, "get_email_details", return_value=orig),
            patch.object(self.client, "save_draft") as mock_draft,
        ):
            result = self.client.reply_email(
                mail_id="42",
                body="Dziękuję za odpowiedź.",
                quote_original=True,
                save_as_draft=True,
            )

        self.assertEqual(result["to"], "jerzy.stefanowski@cs.put.poznan.pl")
        self.assertEqual(result["subject"], "Re: Praca magisterska")
        self.assertEqual(result["in_reply_to"], "<msg-2@cs.put.poznan.pl>")
        self.assertEqual(
            result["references"], "<msg-1@student.put.poznan.pl> <msg-2@cs.put.poznan.pl>"
        )
        self.assertTrue(result["draft"])
        mock_draft.assert_called_once()
        sent_body = mock_draft.call_args[0][2]
        self.assertIn("> Pierwsza linia", sent_body)
        self.assertIn("> Druga linia", sent_body)


if __name__ == "__main__":
    unittest.main()
