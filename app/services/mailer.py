"""Envoi d'e-mails transactionnels (code de confirmation) via SMTP."""

import logging
import smtplib
from html import escape as html_escape
from email.message import EmailMessage
from email.utils import formataddr

from app.config import APP_URL, MAIL_CONSOLE, MAIL_FROM_NAME, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER

log = logging.getLogger("mailer")


class MailError(Exception):
    pass


def mail_enabled() -> bool:
    return MAIL_CONSOLE or bool(SMTP_USER and SMTP_PASSWORD)


def send_mail(to: str, subject: str, text: str, html: str | None = None, reply_to: str | None = None) -> None:
    if MAIL_CONSOLE:
        print(f"[MAIL_CONSOLE] À : {to}\nObjet : {subject}\n{text}\n", flush=True)
        return
    if not (SMTP_USER and SMTP_PASSWORD):
        raise MailError("Envoi d'e-mails non configuré (SMTP_USER / SMTP_PASSWORD).")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((MAIL_FROM_NAME, SMTP_USER))
    msg["To"] = to
    if reply_to:
        msg["Reply-To"] = reply_to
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


def send_application_accepted(to: str, name: str) -> None:
    """Envoyé au candidat quand sa demande est acceptée : explique comment
    ouvrir l'espace bénévole (première connexion avec son adresse e-mail)."""
    link = f"{APP_URL}/forgot-password"
    subject = "Bienvenue dans l'équipe ! – Made in Hautrage"
    text = (
        f"Bonjour {name},\n\n"
        "Bonne nouvelle : ta demande est acceptée, bienvenue dans l'équipe de bénévoles de Made in Hautrage !\n\n"
        "Tu as désormais accès à ton espace bénévole. Pour l'ouvrir la première fois :\n"
        f"1. Va sur cette page : {link}\n"
        "2. Encode l'adresse e-mail à laquelle tu lis ce message.\n"
        "3. Tu reçois un code par e-mail : saisis-le, puis choisis ton mot de passe.\n\n"
        "Ensuite, tu retrouves ton espace quand tu veux, directement depuis ton téléphone. "
        "Tu y verras les tâches où l'équipe a besoin de toi et les autres bénévoles qui y participent.\n\n"
        "Si quelque chose ne marche pas, réponds simplement à ce message.\n\n"
        "À très vite,\nL'équipe d'organisation de Made in Hautrage\n"
    )
    n = html_escape(name)
    html = (
        f"<p>Bonjour {n},</p>"
        "<p>Bonne nouvelle : ta demande est acceptée, <strong>bienvenue dans l'équipe de bénévoles</strong> de Made in Hautrage !</p>"
        "<p>Tu as désormais accès à ton espace bénévole. Pour l'ouvrir la première fois :</p>"
        f"<ol><li>Va sur <a href=\"{link}\">cette page</a>.</li>"
        "<li>Encode l'adresse e-mail à laquelle tu lis ce message.</li>"
        "<li>Tu reçois un code par e-mail : saisis-le, puis choisis ton mot de passe.</li></ol>"
        "<p>Ensuite, tu retrouves ton espace quand tu veux, directement depuis ton téléphone. "
        "Tu y verras les tâches où l'équipe a besoin de toi et les autres bénévoles qui y participent.</p>"
        "<p>Si quelque chose ne marche pas, réponds simplement à ce message.</p>"
        "<p>À très vite,<br>L'équipe d'organisation de Made in Hautrage</p>"
    )
    send_mail(to, subject, text, html, reply_to=SMTP_USER)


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
