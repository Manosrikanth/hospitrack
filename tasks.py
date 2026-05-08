from celery import shared_task
from django.utils import timezone
from .models import Appointment
from .views import send_patient_sms

@shared_task
def send_sms_reminders():
    now = timezone.now()
    reminder_times = [60, 30, 10]  # minutes before appointment

    for minutes in reminder_times:
        target_time = now + timezone.timedelta(minutes=minutes)
        appointments = Appointment.objects.filter(
            appointment_date=target_time.date(),
            appointment_time__hour=target_time.hour,
            appointment_time__minute=target_time.minute
        )
        for appt in appointments:
            phone = appt.patient.phone
            # Custom reminder message
            reminder_msg = f"Reminder: Your appointment with {appt.doctor.full_name} is in {minutes} minutes at {appt.appointment_time.strftime('%H:%M')}. Please arrive on time."
            send_patient_sms(phone, appt, custom_message=reminder_msg)
