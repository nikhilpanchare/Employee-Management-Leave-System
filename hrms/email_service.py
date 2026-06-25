import logging
import time
import smtplib
import socket
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.conf import settings
from hrms.models import EmailLog, User

logger = logging.getLogger(__name__)

def validate_recipient_email(email_str):
    if not email_str:
        return False
    try:
        validate_email(email_str)
        return True
    except ValidationError:
        return False

def send_html_email(email_type, recipient_email, subject, context, max_retries=3):
    """
    Validates recipient email, renders HTML templates, sends the email via SMTP,
    implements up to 3 retries on failure, and logs everything to EmailLog.
    """
    logger.info(f"Attempting to send {email_type} email to {recipient_email} with subject '{subject}'")

    # 1. Validation
    if not recipient_email:
        err_msg = "Recipient email is empty"
        logger.error(err_msg)
        EmailLog.objects.create(
            recipient='unknown',
            subject=subject,
            email_type=email_type,
            status='Failed',
            error_message=err_msg
        )
        return False

    if not validate_recipient_email(recipient_email):
        err_msg = f"Invalid email format: '{recipient_email}'"
        logger.error(err_msg)
        EmailLog.objects.create(
            recipient=recipient_email,
            subject=subject,
            email_type=email_type,
            status='Failed',
            error_message=err_msg
        )
        return False

    # Check if user exists with matching email
    user_exists = User.objects.filter(email=recipient_email).exists()
    if not user_exists:
        err_msg = f"No active user matches email '{recipient_email}'"
        logger.warning(err_msg)
        EmailLog.objects.create(
            recipient=recipient_email,
            subject=subject,
            email_type=email_type,
            status='Failed',
            error_message=err_msg
        )
        return False

    # 2. Render Template
    try:
        template_name = f"emails/{email_type}.html"
        html_content = render_to_string(template_name, context)
        text_content = strip_tags(html_content)
    except Exception as e:
        err_msg = f"Template rendering failed: {e}"
        logger.error(err_msg)
        EmailLog.objects.create(
            recipient=recipient_email,
            subject=subject,
            email_type=email_type,
            status='Failed',
            error_message=err_msg
        )
        return False

    # 3. SMTP Send & Retry Logic
    from_email = settings.DEFAULT_FROM_EMAIL or 'ELMS Admin <elms@company.com>'
    
    attempts = 0
    success = False
    last_error = ""

    while attempts < max_retries and not success:
        attempts += 1
        try:
            connection = get_connection(fail_silently=False)
            # Verify connection works
            connection.open()
            
            # Send email
            msg = EmailMultiAlternatives(
                subject=subject,
                body=text_content,
                from_email=from_email,
                to=[recipient_email],
                connection=connection
            )
            msg.attach_alternative(html_content, "text/html")
            msg.send()
            
            success = True
            logger.info(f"Successfully sent email to {recipient_email} on attempt {attempts}")
        except (smtplib.SMTPException, socket.error, Exception) as e:
            last_error = f"Attempt {attempts} failed: {e}"
            logger.warning(last_error)
            if attempts < max_retries:
                time.sleep(1) # Wait 1 second before retrying

    # 4. Logging results to database
    if success:
        EmailLog.objects.create(
            recipient=recipient_email,
            subject=subject,
            email_type=email_type,
            status='Success',
            error_message=None
        )
        return True
    else:
        logger.error(f"All {max_retries} attempts failed to send email to {recipient_email}. Error: {last_error}")
        EmailLog.objects.create(
            recipient=recipient_email,
            subject=subject,
            email_type=email_type,
            status='Failed',
            error_message=last_error
        )
        return False
