"""Envoi d'e-mails transactionnels (code de confirmation) via SMTP."""

import logging
import smtplib
from html import escape as html_escape
from email.message import EmailMessage
from email.utils import formataddr

from app.config import MAIL_CONSOLE, MAIL_FROM_NAME, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER

log = logging.getLogger("mailer")


class MailError(Exception):
    pass


def mail_enabled() -> bool:
    return MAIL_CONSOLE or bool(SMTP_USER and SMTP_PASSWORD)


def send_mail(to: str, subject: str, text: str, html: str | None = None) -> None:
    if MAIL_CONSOLE:
        print(f"[MAIL_CONSOLE] À : {to}\nObjet : {subject}\n{text}\n", flush=True)
        return
    if not (SMTP_USER and SMTP_PASSWORD):
        raise MailError("Envoi d'e-mails non configuré (SMTP_USER / SMTP_PASSWORD).")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((MAIL_FROM_NAME, SMTP_USER))
    msg["To"] = to
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as smtp:
            smtp.starttls()
            smtp.login(SMTP_USER, SMTP_PASSWORD)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        log.error("Échec d'envoi d'e-mail : %s", exc.__class__.__name__)
        raise MailError("Échec d'envoi d'e-mail.") from exc


def send_code_mail(to: str, name: str, code: str, minutes: int) -> None:
    subject = "Ton code de connexion – Made in Hautrage"
    text = (
        f"Bonjour {name},\n\n"
        f"Ton code de confirmation pour l'application d'organisation de Made in Hautrage : {code}\n\n"
        f"Il est valable {minutes} minutes. Si tu n'as rien demandé, ignore simplement ce message.\n"
    )
    name = html_escape(name)
    html = (
        f"<p>Bonjour {name},</p>"
        f"<p>Ton code de confirmation pour l'application d'organisation de Made in Hautrage :</p>"
        f"<p style=\"font-size:28px;letter-spacing:6px;font-weight:bold\">{code}</p>"
        f"<p>Il est valable {minutes} minutes. Si tu n'as rien demandé, ignore simplement ce message.</p>"
    )
    send_mail(to, subject, text, html)


def send_application_ack(to: str, name: str) -> None:
    """Accusé de réception envoyé au candidat bénévole."""
    subject = "Ta candidature de bénévole – Made in Hautrage"
    text = (
        f"Bonjour {name},\n\n"
        "Nous avons bien reçu ta demande pour devenir bénévole au festival Made in Hautrage. Merci !\n\n"
        "Nous la traitons dans les meilleurs délais et nous te recontacterons.\n\n"
        "L'équipe d'organisation de Made in Hautrage\n"
    )
    html = (
        f"<p>Bonjour {html_escape(name)},</p>"
        "<p>Nous avons bien reçu ta demande pour devenir bénévole au festival Made in Hautrage. Merci !</p>"
        "<p>Nous la traitons dans les meilleurs délais et nous te recontacterons.</p>"
        "<p>L'équipe d'organisation de Made in Hautrage</p>"
    )
    send_mail(to, subject, text, html)


def send_application_alert(to: str, applicant_name: str) -> None:
    """Alerte envoyée aux organisateurs à chaque nouvelle candidature."""
    subject = "Nouvelle candidature de bénévole"
    text = (
        f"{applicant_name} vient de poser sa candidature pour devenir bénévole.\n\n"
        "Ouvre l'application, onglet Ressources, section « Nouvelles candidatures bénévoles » pour l'accepter ou la refuser.\n"
    )
    send_mail(to, subject, text)


def send_report_alert(to: str, author: str, description: str | None, has_photo: bool) -> None:
    """Alerte envoyée aux organisateurs à chaque nouveau signalement."""
    subject = f"Nouveau signalement de {author}"
    extra = " (avec photo)" if has_photo else ""
    text = (
        f"{author} a envoyé un signalement{extra} :\n\n"
        f"{(description or '(pas de description)')[:500]}\n\n"
        "Ouvre l'application, onglet Signalements, pour le consulter.\n"
    )
    send_mail(to, subject, text)
