from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from django.core.paginator import Paginator
from datetime import date, datetime, timedelta
from django.db.models import Count
import json
import logging
from .models import (
    Appointment, 
    OPDSchedule, 
    PatientOPDSchedule, 
    OPDRegistration,
)
from accounts.models import Doctor, User
from django.db.models.functions import TruncDate
from django.utils import timezone


@login_required
def admin_dashboard(request):
    """Admin dashboard for appointment management"""
    if not request.user.is_staff and not request.user.user_type == 'admin':
        messages.error(request, 'You do not have permission to access this page.')
        return redirect('home')

    # Get today's date
    today = timezone.now().date()
    
    # Get appointments statistics
    today_appointments = Appointment.objects.filter(
        appointment_date=today
    ).select_related('doctor', 'patient')
    
    upcoming_appointments = Appointment.objects.filter(
        appointment_date__gt=today,
        status='scheduled'
    ).select_related('doctor', 'patient').order_by('appointment_date')[:5]
    
    # Get appointments by status
    appointments_by_status = Appointment.objects.values('status').annotate(
        count=Count('id')
    )

    # Get appointments by doctor for today
    appointments_by_doctor = Appointment.objects.filter(
        appointment_date=today
    ).values(
        'doctor__user__first_name',
        'doctor__user__last_name'
    ).annotate(
        count=Count('id')
    )

    # Get OPD statistics
    today_opd = OPDRegistration.objects.filter(
        registration_date=today
    ).select_related('doctor')
    
    opd_by_status = OPDRegistration.objects.filter(
        registration_date=today
    ).values('status').annotate(
        count=Count('id')
    )

    # Get discharge statistics
    from patients.models import PatientDischarge, Patient
    today_discharges = PatientDischarge.objects.filter(
        discharge_date__date=today
    ).select_related('patient', 'discharged_by')
    
    # Get patients ready for discharge (completed appointments)
    patients_ready_for_discharge = Patient.objects.filter(
        appointments__appointment_date=today,
        appointments__status='completed',
        is_active=True
    ).exclude(
        id__in=PatientDischarge.objects.values_list('patient_id', flat=True)
    ).distinct()

    # Get daily appointment counts for the last 7 days
    last_7_days = Appointment.objects.filter(
        appointment_date__gte=today - timedelta(days=7),
        appointment_date__lte=today
    ).annotate(
        date=TruncDate('appointment_date')
    ).values('date').annotate(
        count=Count('id')
    ).order_by('date')

    context = {
        'today_appointments': today_appointments,
        'upcoming_appointments': upcoming_appointments,
        'appointments_by_status': appointments_by_status,
        'appointments_by_doctor': appointments_by_doctor,
        'today_opd': today_opd,
        'opd_by_status': opd_by_status,
        'last_7_days': last_7_days,
        'today': today,
        'total_today': today_appointments.count(),
        'total_upcoming': upcoming_appointments.count(),
        'total_opd_today': today_opd.count(),
        # Discharge statistics
        'today_discharges': today_discharges,
        'patients_ready_for_discharge': patients_ready_for_discharge,
        'total_discharges_today': today_discharges.count(),
        'patients_ready_count': patients_ready_for_discharge.count(),
    }
    
    return render(request, 'appointments/admin_dashboard.html', context)


@login_required
def appointment_list(request):
    """List all appointments"""
    appointments = Appointment.objects.all().order_by('-appointment_date', '-appointment_time')
    return render(request, 'appointments/list.html', {'appointments': appointments})

@login_required
def appointment_create(request):
    """Create a new appointment"""
    import logging
    logger = logging.getLogger(__name__)

    logger.info(f"User {request.user} attempting to access appointment creation page.")
    # Allow admin, doctors and Django staff users to create appointments
    if not (request.user.user_type in ['admin', 'doctor'] or request.user.is_staff):
        messages.error(request, 'Access denied. Admin or Doctor privileges required.')
        logger.warning(f"User {request.user} denied access to appointment creation.")
        return redirect('appointments:list')

    if request.method == 'POST':
        logger.info("POST request received for appointment creation.")
        try:
            from datetime import datetime
            from patients.models import Patient
            from accounts.models import Doctor

            # Get form data
            patient_id = request.POST.get('patient')
            doctor_id = request.POST.get('doctor')
            appointment_date = request.POST.get('appointment_date')
            appointment_time = request.POST.get('appointment_time')
            appointment_type = request.POST.get('appointment_type', 'consultation')
            reason = request.POST.get('reason', '')
            notes = request.POST.get('notes', '')

            # Debug logging for form data
            logger.info("Form Data Validation:")
            logger.info(f"Patient ID: {patient_id}")
            logger.info(f"Doctor ID: {doctor_id}")
            logger.info(f"Date: {appointment_date}")
            logger.info(f"Time: {appointment_time}")

            # Validate required fields
            missing_fields = []
            if not patient_id:
                missing_fields.append("Patient")
            if not doctor_id:
                missing_fields.append("Doctor")
            if not appointment_date:
                missing_fields.append("Appointment Date")
            if not appointment_time:
                missing_fields.append("Appointment Time")

            if missing_fields:
                error_msg = f'Please fill in all required fields: {", ".join(missing_fields)}'
                logger.warning(f"Validation failed: {error_msg}")
                messages.error(request, error_msg)
                return render(request, 'appointments/create.html', get_appointment_context())

            # Get patient and doctor objects
            patient = Patient.objects.get(id=patient_id)
            doctor = Doctor.objects.get(pk=doctor_id)

            # Parse date and time
            appointment_datetime = datetime.strptime(f"{appointment_date} {appointment_time}", "%Y-%m-%d %H:%M")

            # Check for conflicting appointments
            existing_appointment = Appointment.objects.filter(
                doctor=doctor,
                appointment_date=appointment_datetime.date(),
                appointment_time=appointment_datetime.time(),
                status__in=['scheduled', 'in_progress']
            ).first()

            if existing_appointment:
                messages.error(request, f'{doctor.full_name} already has an appointment at this time.')
                return render(request, 'appointments/create.html', get_appointment_context())

            # Generate appointment ID
            import random
            import string
            appointment_id = f"APT{random.randint(1000, 9999)}"
            while Appointment.objects.filter(appointment_id=appointment_id).exists():
                appointment_id = f"APT{random.randint(1000, 9999)}"

            # Create appointment
            appointment = Appointment.objects.create(
                appointment_id=appointment_id,
                patient=patient,
                doctor=doctor,
                appointment_date=appointment_datetime.date(),
                appointment_time=appointment_datetime.time(),
                appointment_type=appointment_type,
                reason=reason,
                notes=notes,
                status='scheduled',
                created_by=request.user
            )

            messages.success(request, f'Appointment scheduled successfully for {patient.full_name} with {doctor.full_name} on {appointment_datetime.strftime("%B %d, %Y at %I:%M %p")}.')
            return redirect('appointments:list')

        except Patient.DoesNotExist:
            messages.error(request, 'Selected patient not found.')
        except Doctor.DoesNotExist:
            messages.error(request, 'Selected doctor not found.')
        except ValueError as e:
            messages.error(request, 'Invalid date or time format.')
        except Exception as e:
            logger.error(f"An unexpected error occurred: {str(e)}", exc_info=True)
            messages.error(request, f'Error creating appointment: {str(e)}')

    logger.info("Rendering appointment creation form.")
    return render(request, 'appointments/create.html', get_appointment_context())

def get_appointment_context():
    """Get context data for appointment forms"""
    from patients.models import Patient
    from accounts.models import Doctor

    return {
        'patients': Patient.objects.filter(is_active=True).order_by('first_name', 'last_name'),
        'doctors': Doctor.objects.all().order_by('user__first_name', 'user__last_name'),
        'appointment_types': [
            ('consultation', 'Consultation'),
            ('follow_up', 'Follow-up'),
            ('emergency', 'Emergency'),
            ('surgery', 'Surgery'),
            ('checkup', 'Regular Checkup'),
        ]
    }

@login_required
def appointment_schedule(request):
    """View appointment schedule"""
    from datetime import datetime, time
    from accounts.models import Doctor

    current_date = datetime.now().date()

    # Get today's appointments
    today_appointments = Appointment.objects.filter(appointment_date=current_date)
    pending_appointments = today_appointments.filter(status='scheduled')
    completed_appointments = today_appointments.filter(status='completed')

    # Get available doctors
    available_doctors = Doctor.objects.all()

    # Generate time slots
    morning_slots = []
    afternoon_slots = []
    evening_slots = []

    # Morning slots (9 AM - 12 PM)
    for hour in range(9, 12):
        for minute in [0, 30]:
            slot_time = time(hour, minute)
            slot_str = slot_time.strftime("%I:%M %p")

            # Check if slot is booked
            appointment = today_appointments.filter(appointment_time=slot_time).first()
            if appointment:
                morning_slots.append({
                    'time': slot_str,
                    'is_booked': True,
                    'patient_name': appointment.patient.get_full_name(),
                    'doctor_name': appointment.doctor.full_name if appointment.doctor else 'N/A'
                })
            else:
                morning_slots.append({
                    'time': slot_str,
                    'is_booked': False,
                    'patient_name': '',
                    'doctor_name': ''
                })

    # Afternoon slots (1 PM - 5 PM)
    for hour in range(13, 17):
        for minute in [0, 30]:
            slot_time = time(hour, minute)
            slot_str = slot_time.strftime("%I:%M %p")

            appointment = today_appointments.filter(appointment_time=slot_time).first()
            if appointment:
                afternoon_slots.append({
                    'time': slot_str,
                    'is_booked': True,
                    'patient_name': appointment.patient.get_full_name(),
                    'doctor_name': appointment.doctor.full_name if appointment.doctor else 'N/A'
                })
            else:
                afternoon_slots.append({
                    'time': slot_str,
                    'is_booked': False,
                    'patient_name': '',
                    'doctor_name': ''
                })

    # Evening slots (6 PM - 9 PM)
    for hour in range(18, 21):
        for minute in [0, 30]:
            slot_time = time(hour, minute)
            slot_str = slot_time.strftime("%I:%M %p")

            appointment = today_appointments.filter(appointment_time=slot_time).first()
            if appointment:
                evening_slots.append({
                    'time': slot_str,
                    'is_booked': True,
                    'patient_name': appointment.patient.get_full_name(),
                    'doctor_name': appointment.doctor.full_name if appointment.doctor else 'N/A'
                })
            else:
                evening_slots.append({
                    'time': slot_str,
                    'is_booked': False,
                    'patient_name': '',
                    'doctor_name': ''
                })

    context = {
        'current_date': current_date,
        'today_appointments': today_appointments,
        'pending_appointments': pending_appointments,
        'completed_appointments': completed_appointments,
        'available_doctors': available_doctors,
        'morning_slots': morning_slots,
        'afternoon_slots': afternoon_slots,
        'evening_slots': evening_slots,
    }

    return render(request, 'appointments/schedule.html', context)

@login_required
def opd_schedule(request):
    """View daily OPD appointments - Simple view"""
    from datetime import date
    from accounts.models import Doctor

    today = date.today()

    # Get today's OPD registrations and other related data
    today_opd = OPDRegistration.objects.filter(registration_date=today)
    waiting_patients = today_opd.filter(status='waiting')
    consulted_patients = today_opd.filter(status='completed')
    opd_doctors = Doctor.objects.filter(
        user__is_active=True,
        duty_status='on_duty'
    ).select_related('user')

    # Group appointments by doctor
    doctor_appointments = {}
    for appointment in today_opd.select_related('doctor__user').order_by('doctor', 'queue_number'):
        doctor_name = appointment.doctor.full_name
        if doctor_name not in doctor_appointments:
            doctor_appointments[doctor_name] = {
                'doctor': appointment.doctor,
                'appointments': []
            }
        doctor_appointments[doctor_name]['appointments'].append(appointment)

    # Get department statistics
    department_stats = {}
    for doctor in opd_doctors:
        dept = doctor.department
        if dept not in department_stats:
            department_stats[dept] = {
                'total_patients': 0,
                'waiting': 0,
                'consulting': 0,
                'completed': 0,
                'doctors': []
            }
        department_stats[dept]['doctors'].append(doctor)
        dept_appointments = today_opd.filter(doctor=doctor)
        department_stats[dept]['total_patients'] += dept_appointments.count()
        department_stats[dept]['waiting'] += dept_appointments.filter(status='waiting').count()
        department_stats[dept]['consulting'] += dept_appointments.filter(status='consulting').count()
        department_stats[dept]['completed'] += dept_appointments.filter(status='completed').count()

    context = {
        'today': today,
        'today_opd': today_opd,
        'waiting_patients': waiting_patients,
        'consulted_patients': consulted_patients,
        'opd_doctors': opd_doctors,
        'doctor_appointments': doctor_appointments,
        'department_stats': department_stats,
        'total_appointments': today_opd.count(),
        'total_doctors': opd_doctors.count(),
        'emergency_cases': today_opd.filter(is_emergency=True).count(),
        'morning_appointments': today_opd.filter(preferred_time__lt='12:00').count(),
        'afternoon_appointments': today_opd.filter(preferred_time__gte='12:00', preferred_time__lt='17:00').count(),
        'evening_appointments': today_opd.filter(preferred_time__gte='17:00').count(),
    }

    return render(request, 'appointments/opd_schedule_simple.html', context)

@login_required
def opd_schedule_create(request):
    """Create OPD schedule for patients (Admin only)"""
    if request.user.user_type != 'admin':
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('appointments:list')

    if request.method == 'POST':
        try:
            from datetime import datetime
            from patients.models import Patient
            from accounts.models import Doctor
            from .models import PatientOPDSchedule

            # Get form data
            patient_id = request.POST.get('patient')
            doctor_id = request.POST.get('doctor')
            schedule_date = request.POST.get('schedule_date')
            time_slot = request.POST.get('time_slot')
            reason = request.POST.get('reason', '')
            special_instructions = request.POST.get('special_instructions', '')
            is_recurring = request.POST.get('is_recurring') == 'on'
            recurring_weeks = int(request.POST.get('recurring_weeks', 1))

            # Validate required fields
            if not all([patient_id, doctor_id, schedule_date, time_slot, reason]):
                messages.error(request, 'Please fill in all required fields.')
                return render(request, 'appointments/opd_schedule_create.html', get_opd_context())

            # Get patient and doctor objects
            patient = Patient.objects.get(id=patient_id)
            doctor = Doctor.objects.get(pk=doctor_id)

            # Parse date
            schedule_date_obj = datetime.strptime(schedule_date, "%Y-%m-%d").date()

            # Check for conflicting schedules
            existing_schedule = PatientOPDSchedule.objects.filter(
                doctor=doctor,
                schedule_date=schedule_date_obj,
                time_slot=time_slot,
                status__in=['scheduled', 'in_progress']
            ).first()

            if existing_schedule:
                messages.error(request, f'{doctor.full_name} already has an OPD schedule at this time.')
                return render(request, 'appointments/opd_schedule_create.html', get_opd_context())

            # Generate schedule ID
            import random
            schedule_id = f"OPD{random.randint(1000, 9999)}"
            while PatientOPDSchedule.objects.filter(schedule_id=schedule_id).exists():
                schedule_id = f"OPD{random.randint(1000, 9999)}"

            # Create OPD schedule
            opd_schedule = PatientOPDSchedule.objects.create(
                schedule_id=schedule_id,
                patient=patient,
                doctor=doctor,
                schedule_date=schedule_date_obj,
                time_slot=time_slot,
                reason=reason,
                special_instructions=special_instructions,
                is_recurring=is_recurring,
                recurring_weeks=recurring_weeks,
                status='scheduled',
                created_by=request.user
            )

            # Create recurring schedules if requested
            if is_recurring and recurring_weeks > 1:
                from datetime import timedelta
                for week in range(1, recurring_weeks):
                    next_date = schedule_date_obj + timedelta(weeks=week)
                    next_schedule_id = f"OPD{random.randint(1000, 9999)}"
                    while PatientOPDSchedule.objects.filter(schedule_id=next_schedule_id).exists():
                        next_schedule_id = f"OPD{random.randint(1000, 9999)}"

                    PatientOPDSchedule.objects.create(
                        schedule_id=next_schedule_id,
                        patient=patient,
                        doctor=doctor,
                        schedule_date=next_date,
                        time_slot=time_slot,
                        reason=reason,
                        special_instructions=special_instructions,
                        is_recurring=True,
                        recurring_weeks=1,
                        status='scheduled',
                        created_by=request.user
                    )

            success_msg = f'OPD schedule created successfully for {patient.full_name} with {doctor.full_name}'
            if is_recurring and recurring_weeks > 1:
                success_msg += f' for {recurring_weeks} weeks'
            messages.success(request, success_msg)
            return redirect('appointments:opd_schedule')

        except Patient.DoesNotExist:
            messages.error(request, 'Selected patient not found.')
        except Doctor.DoesNotExist:
            messages.error(request, 'Selected doctor not found.')
        except ValueError as e:
            messages.error(request, 'Invalid date format.')
        except Exception as e:
            messages.error(request, f'Error creating OPD schedule: {str(e)}')

    return render(request, 'appointments/opd_schedule_create.html', get_opd_context())

@login_required
def opd_registration(request):
    """OPD Registration for walk-in patients - Admin only"""
    # Check if user is admin
    if request.user.user_type != 'admin':
        messages.error(request, 'Only administrators can register patients for OPD.')
        return redirect('appointments:opd_queue')
        
    # Check if request came from OPD management page
    is_from_management = request.POST.get('source') == 'opd_management'

    if request.method == 'POST':
        try:
            from datetime import datetime
            from accounts.models import Doctor
            from .models import OPDRegistration
            from django.http import JsonResponse

            # Debug: Print all POST data
            print("\n=== OPD Registration Form Data ===")
            print("POST data received:", dict(request.POST))
            print("Files:", dict(request.FILES))
            print("Headers:", dict(request.headers))
            print("=" * 50)

            # Get and validate form data with detailed debugging
            form_data = {}
            
            # Required fields with validation
            required_fields = {
                'patient_name': None,
                'age': None,
                'gender': None,
                'phone': None,
                'address': None,
                'doctor': None,
                'visit_type': None,
                'chief_complaint': None,
                'preferred_time': None
            }
            
            # Process each field
            for field, value in required_fields.items():
                form_data[field] = request.POST.get(field, '').strip()
                print(f"Field '{field}': {form_data[field]}")

            # Additional optional fields
            form_data['symptoms'] = request.POST.get('symptoms', '').strip()
            form_data['is_emergency'] = request.POST.get('is_emergency') == 'on'
            form_data['payment_method'] = request.POST.get('payment_method', 'cash').strip()

            # Extract individual variables for clarity
            patient_name = form_data['patient_name']
            age = form_data['age']
            gender = form_data['gender']
            phone = form_data['phone']
            address = form_data['address']
            doctor_id = form_data['doctor']
            visit_type = form_data['visit_type']
            chief_complaint = form_data['chief_complaint']
            preferred_time = form_data['preferred_time']
            symptoms = form_data['symptoms']
            is_emergency = form_data['is_emergency']
            payment_method = form_data['payment_method']

            print("\n=== Extracted Field Values ===")
            for key, value in form_data.items():
                print(f"{key}: {value}")

            print("\n=== Form Validation ===")
            
            # Detailed field validation
            missing_fields = []
            validation_errors = []
            
            # Required fields validation
            if not patient_name: 
                missing_fields.append('Patient Name')
                print("Patient Name missing")
                
            if not age:
                missing_fields.append('Age')
                print("Age missing")
            else:
                try:
                    age_val = int(age)
                    if age_val <= 0 or age_val > 120:
                        validation_errors.append('Age must be between 1 and 120')
                        print(f"Invalid age value: {age}")
                except ValueError:
                    validation_errors.append('Age must be a number')
                    print(f"Age not a number: {age}")
            
            if not gender: 
                missing_fields.append('Gender')
                print("Gender missing")
            elif gender not in [choice[0] for choice in OPDRegistration.GENDER_CHOICES]:
                validation_errors.append('Invalid gender selection')
                print(f"Invalid gender: {gender}")
            
            if not phone: 
                missing_fields.append('Phone')
                print("Phone missing")
            elif len(phone) < 10:
                validation_errors.append('Phone number must be at least 10 digits')
                print(f"Invalid phone: {phone}")
            
            if not address: 
                missing_fields.append('Address')
                print("Address missing")
            
            if not chief_complaint: 
                missing_fields.append('Chief Complaint')
                print("Chief Complaint missing")
            
            if not preferred_time: 
                missing_fields.append('Preferred Time')
                print("Preferred Time missing")
            
            # Special validation for doctor
            print(f"\nDoctor validation:")
            print(f"Doctor ID received: {doctor_id}")
            try:
                if not doctor_id:
                    missing_fields.append('Doctor')
                    print("Doctor ID missing")
                else:
                    # Try to get the doctor to validate the ID
                    doctor = Doctor.objects.select_related('user').get(user_id=doctor_id)
                    print(f"Found doctor: {doctor.full_name}")
                    if not doctor.user.is_active:
                        validation_errors.append('Selected doctor is not active')
                        print("Doctor not active")
                    if doctor.duty_status != 'on_duty':
                        validation_errors.append('Selected doctor is not on duty')
                        print(f"Doctor not on duty: {doctor.duty_status}")
            except (ValueError, Doctor.DoesNotExist) as e:
                missing_fields.append('Doctor (Invalid Selection)')
                print(f"Doctor lookup error: {str(e)}")
            
            # Combine all validation errors
            all_errors = []
            if missing_fields:
                all_errors.append(f"Please fill in the following required fields: {', '.join(missing_fields)}")
            if validation_errors:
                all_errors.extend(validation_errors)
            
            if all_errors:
                print("\nValidation failed with errors:")
                for error in all_errors:
                    print(f"- {error}")
                    messages.error(request, error)

            if missing_fields:
                error_msg = f'Please fill in the following required fields: {", ".join(missing_fields)}'
                print(f"Validation error: {error_msg}")
                print(f"Doctor ID received: '{doctor_id}'")
                messages.error(request, error_msg)
                
                # Check if request came from modal
                referer = request.META.get('HTTP_REFERER', '')
                # Prepare context with submitted data for re-rendering
                today = datetime.now().date()
                
                # Get active doctors
                active_doctors = Doctor.objects.filter(
                    user__is_active=True,
                    duty_status='on_duty'
                ).select_related('user').order_by('specialization', 'user__first_name')
                
                print("\n=== Re-rendering form ===")
                print(f"Active doctors found: {active_doctors.count()}")
                for doc in active_doctors:
                    print(f"- {doc.full_name} ({doc.duty_status})")
                
                # Get today's registrations
                todays_registrations = OPDRegistration.objects.filter(
                    registration_date=today
                ).order_by('queue_number')
                
                context = {
                    'today': today,
                    'opd_registrations': todays_registrations,
                    'doctors': active_doctors,
                    'total_registrations': todays_registrations.count(),
                    'waiting_count': todays_registrations.filter(status='waiting').count(),
                    'consulting_count': todays_registrations.filter(status='consulting').count(),
                    'completed_count': todays_registrations.filter(status='completed').count(),
                    'visit_types': OPDRegistration.VISIT_TYPE_CHOICES,
                    'gender_choices': OPDRegistration.GENDER_CHOICES,
                    'payment_methods': [('cash', 'Cash'), ('card', 'Card'), ('upi', 'UPI'), ('insurance', 'Insurance')],
                    'form_data': form_data,  # Include processed form data
                    'debug': True,  # Keep debug mode on
                }
                
                print("\nPrepared form data for re-rendering:", form_data)
                
                if 'opd_management' in referer:
                    return render(request, 'appointments/opd_management.html', context)
                return render(request, 'appointments/opd_registration.html', get_opd_registration_context())

            # Get doctor
            try:
                doctor = Doctor.objects.get(pk=int(doctor_id))
                print(f"Doctor found: {doctor.full_name}")
            except (Doctor.DoesNotExist, ValueError):
                messages.error(request, 'Selected doctor not found. Please select a valid doctor.')
                if is_from_management:
                    context = {
                        'today': date.today(),
                        'opd_registrations': OPDRegistration.objects.filter(registration_date=date.today()).order_by('queue_number'),
                        'doctors': Doctor.objects.all(),
                        'total_registrations': OPDRegistration.objects.filter(registration_date=date.today()).count(),
                        'waiting_count': OPDRegistration.objects.filter(registration_date=date.today(), status='waiting').count(),
                        'consulting_count': OPDRegistration.objects.filter(registration_date=date.today(), status='consulting').count(),
                        'completed_count': OPDRegistration.objects.filter(registration_date=date.today(), status='completed').count(),
                        **get_opd_registration_context()
                    }
                    return render(request, 'appointments/opd_management.html', context)
                return render(request, 'appointments/opd_registration.html', get_opd_registration_context())

            # Validate age
            try:
                age_int = int(age)
                if age_int < 0 or age_int > 120:
                    messages.error(request, 'Age must be between 0 and 120 years.')
                    referer = request.META.get('HTTP_REFERER', '')
                    if 'opd_management' in referer:
                        return redirect('appointments:opd_management')
                    return render(request, 'appointments/opd_registration.html', get_opd_registration_context())
            except ValueError:
                messages.error(request, 'Please enter a valid age.')
                referer = request.META.get('HTTP_REFERER', '')
                if 'opd_management' in referer:
                    return redirect('appointments:opd_management')
                return render(request, 'appointments/opd_registration.html', get_opd_registration_context())

            # Create OPD registration
            opd_registration = OPDRegistration.objects.create(
                patient_name=patient_name,
                age=age_int,
                gender=gender,
                phone=phone,
                address=address,
                doctor=doctor,
                visit_type=visit_type,
                chief_complaint=chief_complaint,
                symptoms=symptoms,
                preferred_time=preferred_time,
                is_emergency=is_emergency,
                payment_method=payment_method,
                status='registered',
                created_by=request.user
            )

            # Send notification to doctor
            try:
                send_doctor_notification(doctor, opd_registration)
                # Send SMS to patient if phone number is provided
                if phone:
                    send_patient_sms(phone, opd_registration)
            except Exception as e:
                print(f"Error sending notifications: {str(e)}")

            print(f"OPD Registration created successfully: {opd_registration.opd_number}")
            messages.success(request, f'OPD Registration successful! OPD Number: {opd_registration.opd_number}. Queue Number: {opd_registration.queue_number}. Please proceed to payment counter.')
            
            # Redirect based on source
            if is_from_management:
                return redirect('appointments:opd_management')
            return redirect('appointments:opd_queue')

        except Doctor.DoesNotExist:
            messages.error(request, 'Selected doctor not found.')
        except ValueError as e:
            messages.error(request, 'Invalid age format.')
        except Exception as e:
            messages.error(request, f'Error in OPD registration: {str(e)}')

    return render(request, 'appointments/opd_registration.html', get_opd_registration_context())

@login_required
def opd_queue(request):
    """View OPD queue for today"""
    from datetime import date
    from .models import OPDRegistration

    today = date.today()

    # Get today's OPD registrations - filter by doctor if user is a doctor
    if request.user.user_type == 'doctor':
        # Get the doctor instance for the current user
        try:
            doctor = Doctor.objects.select_related('user').get(user=request.user)
            opd_registrations = OPDRegistration.objects.filter(
                registration_date=today,
                doctor=doctor
            ).order_by('queue_number')
        except Doctor.DoesNotExist:
            opd_registrations = OPDRegistration.objects.none()
    else:
        # Admin or other users can see all OPD registrations
        opd_registrations = OPDRegistration.objects.filter(registration_date=today).order_by('queue_number')

    # Group by doctor
    doctors_queue = {}
    for registration in opd_registrations:
        doctor_name = registration.doctor.full_name
        if doctor_name not in doctors_queue:
            doctors_queue[doctor_name] = {
                'doctor': registration.doctor,
                'registrations': [],
                'waiting': 0,
                'consulting': 0,
                'completed': 0
            }
        doctors_queue[doctor_name]['registrations'].append(registration)

        if registration.status == 'waiting':
            doctors_queue[doctor_name]['waiting'] += 1
        elif registration.status == 'consulting':
            doctors_queue[doctor_name]['consulting'] += 1
        elif registration.status == 'completed':
            doctors_queue[doctor_name]['completed'] += 1

    # Get all active doctors for the registration form
    all_doctors = Doctor.objects.filter(
        user__is_active=True,
        duty_status='on_duty'
    ).select_related('user').order_by('specialization', 'user__first_name')

    context = {
        'today': today,
        'opd_registrations': opd_registrations,
        'doctors_queue': doctors_queue,
        'doctors': all_doctors,
        'total_registrations': opd_registrations.count(),
        'waiting_count': opd_registrations.filter(status='waiting').count(),
        'consulting_count': opd_registrations.filter(status='consulting').count(),
        'completed_count': opd_registrations.filter(status='completed').count(),
        'visit_types': OPDRegistration.VISIT_TYPE_CHOICES,
        'gender_choices': OPDRegistration.GENDER_CHOICES,
        'payment_methods': [
            ('cash', 'Cash'),
            ('card', 'Card'),
            ('upi', 'UPI'),
            ('insurance', 'Insurance'),
        ]
    }

    return render(request, 'appointments/opd_queue.html', context)

@login_required
def opd_management(request):
    """Simplified OPD Management - Admin only"""
    # Check if user is admin
    if request.user.user_type != 'admin':
        messages.error(request, 'Only administrators can access OPD management.')
        return redirect('dashboard')

    today = date.today()

    # First get all doctors to see what we have in the database
    all_docs = Doctor.objects.all().select_related('user')
    print("\nDebug: Database State:")
    print("-" * 40)
    print(f"Total doctors in database: {all_docs.count()}")
    
    for doc in all_docs:
        print(f"\nDoctor: {doc.full_name}")
        print(f"  - User Active: {doc.user.is_active}")
        print(f"  - Username: {doc.user.username}")
        print(f"  - User Type: {doc.user.user_type}")
        print(f"  - Duty Status: {doc.duty_status}")
        print(f"  - Specialization: {doc.specialization}")
        print(f"  - Accepting Patients: {doc.is_accepting_new_patients}")
    
    print("\nQuerying active doctors...")
    print("-" * 40)
    
    # Now try to get doctors with different filter combinations
    active_users = Doctor.objects.filter(user__is_active=True).select_related('user')
    print(f"\nDoctors with active user accounts: {active_users.count()}")
    
    on_duty = Doctor.objects.filter(duty_status='on_duty').select_related('user')
    print(f"Doctors on duty: {on_duty.count()}")
    
    accepting = Doctor.objects.filter(is_accepting_new_patients=True).select_related('user')
    print(f"Doctors accepting patients: {accepting.count()}")
    
    # Get the final filtered set
    all_doctors = Doctor.objects.filter(
        user__is_active=True,
        duty_status='on_duty'
    ).select_related('user').order_by('specialization', 'user__first_name')
    
    # Get today's OPD registrations
    todays_appointments = OPDRegistration.objects.filter(
        registration_date=today
    ).select_related('doctor', 'doctor__user').order_by('queue_number')

    context = {
        'doctors': all_doctors,  # Changed from all_doctors to doctors to match template
        'todays_appointments': todays_appointments,
        'today': today,
    }
    
    # Also add the total counts and choices for the form
    context.update({
        'opd_registrations': todays_appointments,
        'total_registrations': todays_appointments.count(),
        'waiting_count': todays_appointments.filter(status='waiting').count(),
        'consulting_count': todays_appointments.filter(status='consulting').count(),
        'completed_count': todays_appointments.filter(status='completed').count(),
        'visit_types': OPDRegistration.VISIT_TYPE_CHOICES,
        'gender_choices': OPDRegistration.GENDER_CHOICES,
        'payment_methods': [
            ('cash', 'Cash'),
            ('card', 'Card'),
            ('upi', 'UPI'),
            ('insurance', 'Insurance'),
        ],
        'debug': True  # Enable debug output temporarily
    })

    return render(request, 'appointments/opd_management.html', context)

@login_required
def opd_detail(request, registration_id):
    """View OPD registration details"""
    from django.shortcuts import get_object_or_404

    registration = get_object_or_404(OPDRegistration, id=registration_id)

    context = {
        'registration': registration,
    }

    return render(request, 'appointments/opd_detail.html', context)

@login_required
def opd_edit(request, registration_id):
    """Edit OPD registration details"""
    from django.shortcuts import get_object_or_404

    registration = get_object_or_404(OPDRegistration, id=registration_id)

    if request.method == 'POST':
        try:
            # Update registration details
            registration.patient_name = request.POST.get('patient_name', '').strip()
            registration.age = int(request.POST.get('age', 0))
            registration.gender = request.POST.get('gender', '').strip()
            registration.phone = request.POST.get('phone', '').strip()
            registration.address = request.POST.get('address', '').strip()
            registration.chief_complaint = request.POST.get('chief_complaint', '').strip()
            registration.symptoms = request.POST.get('symptoms', '').strip()
            registration.preferred_time = request.POST.get('preferred_time', '').strip()
            registration.visit_type = request.POST.get('visit_type', 'new')
            registration.is_emergency = request.POST.get('is_emergency') == 'on'
            registration.payment_method = request.POST.get('payment_method', 'cash')

            # Validate required fields
            if not all([registration.patient_name, registration.age, registration.gender,
                       registration.phone, registration.address, registration.chief_complaint,
                       registration.preferred_time]):
                messages.error(request, 'Please fill in all required fields.')
                return render(request, 'appointments/opd_edit.html', {
                    'registration': registration,
                    **get_opd_registration_context()
                })

            registration.save()
            messages.success(request, f'✅ OPD registration {registration.opd_number} updated successfully!')
            return redirect('appointments:opd_detail', registration_id=registration.id)

        except ValueError:
            messages.error(request, 'Invalid age format.')
        except Exception as e:
            messages.error(request, f'Error updating registration: {str(e)}')

    context = {
        'registration': registration,
        **get_opd_registration_context()
    }

    return render(request, 'appointments/opd_edit.html', context)

@login_required
def opd_cancel(request, registration_id):
    """Cancel OPD registration"""
    from django.shortcuts import get_object_or_404

    registration = get_object_or_404(OPDRegistration, id=registration_id)

    if request.method == 'POST':
        # Update status to cancelled
        registration.status = 'cancelled'
        registration.save()

        messages.success(request, f'✅ OPD registration {registration.opd_number} has been cancelled successfully!')
        return redirect('appointments:opd_schedule')

    context = {
        'registration': registration,
    }

    return render(request, 'appointments/opd_cancel.html', context)

@login_required
def opd_remove(request, registration_id):
    """Completely remove OPD registration from the system"""
    from django.shortcuts import get_object_or_404

    # Only admin users can remove registrations
    if request.user.user_type != 'admin':
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('appointments:opd_schedule')

    registration = get_object_or_404(OPDRegistration, id=registration_id)

    if request.method == 'POST':
        # Store info for success message before deletion
        opd_number = registration.opd_number
        patient_name = registration.patient_name

        # Delete the OPD registration (this does NOT delete the patient record)
        registration.delete()

        messages.success(request, f'✅ OPD registration {opd_number} for {patient_name} has been completely removed from the system!')
        return redirect('appointments:opd_schedule')

    context = {
        'registration': registration,
    }

    return render(request, 'appointments/opd_remove.html', context)

def get_opd_registration_context():
    """Get context data for OPD registration"""
    from accounts.models import Doctor

    # Get all active doctors and order them
    doctors = Doctor.objects.filter(user__is_active=True).order_by('specialization', 'user__first_name')
    
    # Print debug info
    print(f"Number of doctors available: {doctors.count()}")
    for doctor in doctors:
        print(f"Doctor: {doctor.full_name} (ID: {doctor.user_id})")

    return {
        'doctors': doctors,
        'time_slots': PatientOPDSchedule.TIME_SLOT_CHOICES,
        'visit_types': OPDRegistration.VISIT_TYPE_CHOICES,
        'gender_choices': OPDRegistration.GENDER_CHOICES,
        'payment_methods': [
            ('cash', 'Cash'),
            ('card', 'Card'),
            ('upi', 'UPI'),
            ('insurance', 'Insurance'),
        ],
        'debug': True  # Enable debug output in template
    }

def get_opd_context():
    """Get context data for OPD schedule forms"""
    from patients.models import Patient
    from accounts.models import Doctor

    return {
        'patients': Patient.objects.filter(is_active=True).order_by('first_name', 'last_name'),
        'doctors': Doctor.objects.all().order_by('specialization', 'user__first_name'),
        'time_slots': PatientOPDSchedule.TIME_SLOT_CHOICES,
    }


def send_doctor_notification(doctor, opd_registration):
    """Send email notification to doctor about new OPD registration"""
    if not doctor.user.email:
        print(f"No email found for {doctor.full_name}")
        # still create an in-app notification even if email is missing
    
    subject = f"New OPD Registration: {opd_registration.opd_number}"
    message = f"""Dear {doctor.full_name},

A new patient has been registered for OPD consultation with you.

Patient Details:
Name: {opd_registration.patient_name}
Age: {opd_registration.age}
Gender: {opd_registration.gender}
Queue Number: {opd_registration.queue_number}
Preferred Time: {opd_registration.preferred_time}
Chief Complaint: {opd_registration.chief_complaint}

Please check your OPD queue for more details.

Regards,
HospiTrack System"""
    
    # Create in-app notification record (if Notification model exists)
    try:
        from accounts.models import Notification
        Notification.objects.create(
            recipient=doctor.user,
            sender=None,
            notification_type='system',
            title=subject,
            message=message
        )
    except Exception:
        # if Notification model unavailable for some reason, continue gracefully
        pass
    
    try:
        if doctor.user.email:
            send_mail(
                subject,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [doctor.user.email],
                fail_silently=False,
            )
            print(f"Email notification sent to {doctor.full_name}")
    except Exception as e:
        print(f"Failed to send email to doctor: {str(e)}")


def send_patient_sms(phone_number, opd_registration, custom_message=None):
    """Send SMS notification to patient about OPD registration or reminders"""
    if custom_message:
        message = custom_message
    else:
        message = f"Your OPD registration is confirmed. OPD Number: {opd_registration.opd_number}. Queue Number: {opd_registration.queue_number}. Doctor: {opd_registration.doctor.full_name}. Please arrive 15 minutes before your preferred time: {opd_registration.preferred_time}."

    # Log the SMS for debugging
    print(f"SMS notification: {message}")

    # Create an in-app notification if the patient is a registered user
    try:
        from patients.models import Patient
        from accounts.models import Notification
        
        patient_user = Patient.objects.filter(phone=phone_number).first()
        if patient_user and hasattr(patient_user, 'user') and patient_user.user:
            Notification.objects.create(
                recipient=patient_user.user,
                sender=None,
                notification_type='system',
                title='OPD Registration Confirmed',
                message=message
            )
            print(f"In-app notification created for patient {patient_user.user.get_full_name()}")
    except Exception as e:
        print(f"Failed to create in-app notification: {str(e)}")

    # Check if Twilio is configured
    sid = getattr(settings, 'TWILIO_ACCOUNT_SID', None)
    token = getattr(settings, 'TWILIO_AUTH_TOKEN', None)
    from_number = getattr(settings, 'TWILIO_PHONE_NUMBER', None)

    if all([sid, token, from_number]):
        try:
            # Only import Twilio if it's configured
            from twilio.rest import Client
            client = Client(sid, token)
            
            # Format the phone number if needed (add country code if not present)
            formatted_phone = phone_number if phone_number.startswith('+') else f"+{phone_number}"
            
            # Send the SMS
            sms_message = client.messages.create(
                body=message,
                from_=from_number,
                to=formatted_phone
            )
            print(f"SMS sent successfully via Twilio. SID: {sms_message.sid}")
            return True
        except ImportError:
            print("Twilio package not installed. SMS notifications are disabled.")
        except Exception as e:
            print(f"Failed to send SMS via Twilio: {str(e)}")
    else:
        print("Twilio is not configured. SMS notifications are disabled.")
    
    return False

@login_required
def appointment_detail(request, appointment_id):
    """View appointment details"""
    appointment = get_object_or_404(Appointment, id=appointment_id)
    return render(request, 'appointments/detail.html', {'appointment': appointment})

@login_required
def appointment_edit(request, appointment_id):
    """Edit appointment"""
    appointment = get_object_or_404(Appointment, id=appointment_id)
    return render(request, 'appointments/edit.html', {'appointment': appointment})

@login_required
def opd_schedule_list(request):
    """List OPD schedules"""
    schedules = OPDSchedule.objects.filter(is_active=True).order_by('weekday', 'start_time')
    return render(request, 'appointments/opd_schedule.html', {'schedules': schedules})

@login_required
def update_appointment_status(request, appointment_id):
    """Update appointment status"""
    if request.method != 'POST':
        return redirect('appointments:detail', appointment_id=appointment_id)

    appointment = get_object_or_404(Appointment, id=appointment_id)
    new_status = request.POST.get('status')

    if new_status in dict(Appointment.STATUS_CHOICES):
        old_status = appointment.status
        appointment.status = new_status
        appointment.save()

        # Log the status change
        from django.contrib.admin.models import LogEntry, CHANGE
        from django.contrib.contenttypes.models import ContentType
        LogEntry.objects.create(
            user_id=request.user.id,
            content_type_id=ContentType.objects.get_for_model(Appointment).id,
            object_id=appointment.id,
            object_repr=str(appointment),
            action_flag=CHANGE,
            change_message=f"Changed status from {old_status} to {new_status}"
        )

        # Send notifications based on status change
        if new_status == 'completed':
            try:
                subject = 'Appointment Completed'
                message = f'Your appointment with {appointment.doctor.full_name} on {appointment.appointment_date} has been completed.'
                if appointment.patient.user and appointment.patient.user.email:
                    send_mail(
                        subject,
                        message,
                        settings.DEFAULT_FROM_EMAIL,
                        [appointment.patient.user.email],
                        fail_silently=True
                    )
            except Exception as e:
                print(f"Failed to send completion notification: {str(e)}")

        messages.success(request, f'Appointment status updated to {appointment.get_status_display()}')
    else:
        messages.error(request, 'Invalid status value')

    return redirect('appointments:detail', appointment_id=appointment_id)

@login_required
def reschedule_appointment(request, appointment_id):
    """Reschedule an appointment"""
    appointment = get_object_or_404(Appointment, id=appointment_id)
    
    if request.method == 'POST':
        try:
            new_date = request.POST.get('appointment_date')
            new_time = request.POST.get('appointment_time')
            
            if not all([new_date, new_time]):
                messages.error(request, 'Please select both date and time')
                return render(request, 'appointments/reschedule.html', {
                    'appointment': appointment,
                    'appointment_types': get_appointment_context()['appointment_types']
                })

            # Parse new datetime
            new_datetime = datetime.strptime(f"{new_date} {new_time}", "%Y-%m-%d %H:%M")

            # Check for conflicts
            existing_appointment = Appointment.objects.filter(
                doctor=appointment.doctor,
                appointment_date=new_datetime.date(),
                appointment_time=new_datetime.time(),
                status__in=['scheduled', 'in_progress']
            ).exclude(id=appointment.id).first()

            if existing_appointment:
                messages.error(
                        request, 
                        f'{appointment.doctor.full_name} already has an appointment at this time.'
                    )
                return render(request, 'appointments/reschedule.html', {
                    'appointment': appointment,
                    'appointment_types': get_appointment_context()['appointment_types']
                })

            # Save old values for notification
            old_date = appointment.appointment_date
            old_time = appointment.appointment_time

            # Update appointment
            appointment.appointment_date = new_datetime.date()
            appointment.appointment_time = new_datetime.time()
            appointment.save()

            # Send notifications
            try:
                subject = 'Appointment Rescheduled'
                message = f'''Your appointment has been rescheduled:
                
                From: {old_date.strftime("%B %d, %Y")} at {old_time.strftime("%I:%M %p")}
To: {appointment.appointment_date.strftime("%B %d, %Y")} at {appointment.appointment_time.strftime("%I:%M %p")}

Doctor: {appointment.doctor.full_name}
'''
                if appointment.patient.user and appointment.patient.user.email:
                    send_mail(
                        subject,
                        message,
                        settings.DEFAULT_FROM_EMAIL,
                        [appointment.patient.user.email],
                        fail_silently=True
                    )
            except Exception as e:
                print(f"Failed to send rescheduling notification: {str(e)}")

            messages.success(
                request,
                f'Appointment rescheduled to {appointment.appointment_date.strftime("%B %d, %Y")} at {appointment.appointment_time.strftime("%I:%M %p")}'
            )
            return redirect('appointments:detail', appointment_id=appointment_id)

        except ValueError:
            messages.error(request, 'Invalid date or time format')
        except Exception as e:
            messages.error(request, f'Error rescheduling appointment: {str(e)}')
    
    return render(request, 'appointments/reschedule.html', {
        'appointment': appointment,
        'appointment_types': get_appointment_context()['appointment_types']
    })

@login_required
def today_appointments(request):
    """Today's appointments for doctors"""
    if request.user.user_type == 'doctor':
        from accounts.models import Doctor
        try:
            doctor = Doctor.objects.get(user=request.user)
            appointments = Appointment.objects.filter(
                doctor=doctor,
                appointment_date=date.today()
            ).order_by('appointment_time')
        except Doctor.DoesNotExist:
            appointments = []
    else:
        appointments = Appointment.objects.filter(
            appointment_date=date.today()
        ).order_by('appointment_time')

    return render(request, 'appointments/today.html', {'appointments': appointments})
@login_required
def discharge_management(request):
    """Discharge management dashboard - Admin only"""
    if request.user.user_type != 'admin':
        messages.error(request, 'Only administrators can access discharge management.')
        return redirect('appointments:admin_dashboard')

    from patients.models import PatientDischarge, Patient
    from datetime import date
    from django.db.models import Q

    today = date.today()
    
    # Get filter parameters
    date_filter = request.GET.get('date', str(today))
    search_query = request.GET.get('search', '')

    # Parse date filter
    try:
        filter_date = datetime.strptime(date_filter, '%Y-%m-%d').date()
    except ValueError:
        filter_date = today

    # Get discharges for the selected date
    discharges = PatientDischarge.objects.filter(
        discharge_date__date=filter_date
    ).select_related('patient', 'discharged_by').order_by('-discharge_date')

    # Apply search filter
    if search_query:
        discharges = discharges.filter(
            Q(patient__first_name__icontains=search_query) |
            Q(patient__last_name__icontains=search_query) |
            Q(patient__patient_id__icontains=search_query)
        )

    # Get patients ready for discharge
    patients_ready = Patient.objects.filter(
        appointments__appointment_date=filter_date,
        appointments__status='completed',
        is_active=True
    ).exclude(
        id__in=PatientDischarge.objects.values_list('patient_id', flat=True)
    ).distinct()

    # Apply search to ready patients
    if search_query:
        patients_ready = patients_ready.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(patient_id__icontains=search_query)
        )

    context = {
        'discharges': discharges,
        'patients_ready': patients_ready,
        'total_discharges': discharges.count(),
        'patients_ready_count': patients_ready.count(),
        'filter_date': filter_date,
        'date_filter': date_filter,
        'search_query': search_query,
        'today': today,
    }

    return render(request, 'appointments/discharge_management.html', context)

@login_required
def discharge_report(request):
    """Generate discharge reports - Admin only"""
    if request.user.user_type != 'admin':
        messages.error(request, 'Only administrators can access discharge reports.')
        return redirect('appointments:admin_dashboard')

    from patients.models import PatientDischarge
    from datetime import date, timedelta

    # Get filter parameters
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    # Default to last 30 days if no dates provided
    if not start_date or not end_date:
        end_date = date.today()
        start_date = end_date - timedelta(days=30)
    else:
        try:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
        except ValueError:
            messages.error(request, 'Invalid date format.')
            return redirect('appointments:discharge_management')

    # Get discharge data
    discharges = PatientDischarge.objects.filter(
        discharge_date__date__gte=start_date,
        discharge_date__date__lte=end_date
    ).select_related('patient', 'discharged_by').order_by('-discharge_date')

    context = {
        'discharges': discharges,
        'total_discharges': discharges.count(),
        'start_date': start_date,
        'end_date': end_date,
    }

    return render(request, 'appointments/discharge_report.html', context)

@login_required
def quick_discharge(request, patient_id):
    """Quick discharge from appointment dashboard - Admin only"""
    if request.user.user_type != 'admin':
        messages.error(request, 'Only administrators can discharge patients.')
        return redirect('appointments:admin_dashboard')

    from patients.models import Patient, PatientDischarge
    
    patient = get_object_or_404(Patient, id=patient_id)

    # Check if patient is already discharged
    existing_discharge = PatientDischarge.objects.filter(patient=patient).first()
    if existing_discharge:
        messages.warning(request, f'Patient {patient.full_name} has already been discharged.')
        return redirect('appointments:discharge_management')

    if request.method == 'POST':
        try:
            # Get form data
            discharge_date_str = request.POST.get('discharge_date')
            final_diagnosis = request.POST.get('final_diagnosis', '').strip()
            treatment_given = request.POST.get('treatment_given', '').strip()
            discharge_summary = request.POST.get('discharge_summary', '').strip()
            follow_up_date_str = request.POST.get('follow_up_date')
            follow_up_doctor_id = request.POST.get('follow_up_doctor')
            follow_up_time_str = request.POST.get('follow_up_time')

            # Validate required fields
            if not all([discharge_date_str, final_diagnosis, treatment_given, discharge_summary]):
                messages.error(request, 'Please fill in all required fields.')
                return render(request, 'appointments/quick_discharge.html', {'patient': patient})

            # Parse discharge date
            discharge_date = datetime.fromisoformat(discharge_date_str.replace('T', ' '))

            # Create discharge record
            discharge = PatientDischarge.objects.create(
                patient=patient,
                discharge_date=discharge_date,
                final_diagnosis=final_diagnosis,
                treatment_given=treatment_given,
                discharge_summary=discharge_summary,
                discharged_by=request.user
            )

            # Mark patient as inactive (discharged)
            patient.is_active = False
            patient.save()

            # Optionally schedule follow-up appointment
            if follow_up_date_str and follow_up_doctor_id and follow_up_time_str:
                try:
                    from accounts.models import Doctor
                    from appointments.models import Appointment
                    from datetime import datetime, time
                    follow_up_date = datetime.strptime(follow_up_date_str, '%Y-%m-%d').date()
                    hours, minutes = map(int, follow_up_time_str.split(':'))
                    follow_up_time = time(hour=hours, minute=minutes)
                    follow_up_doctor = Doctor.objects.get(pk=follow_up_doctor_id)
                    import random
                    appointment_id = f"APT{random.randint(1000, 9999)}"
                    while Appointment.objects.filter(appointment_id=appointment_id).exists():
                        appointment_id = f"APT{random.randint(1000, 9999)}"
                    follow_up_appt = Appointment.objects.create(
                        appointment_id=appointment_id,
                        patient=patient,
                        doctor=follow_up_doctor,
                        appointment_date=follow_up_date,
                        appointment_time=follow_up_time,
                        appointment_type='follow_up',
                        status='scheduled',
                        reason='Follow-up after discharge',
                        notes='',
                        fee=getattr(follow_up_doctor, 'consultation_fee', 0.00),
                        is_paid=False,
                        created_by=request.user
                    )
                    discharge.follow_up_appointment = follow_up_appt
                    discharge.follow_up_date = follow_up_date
                    discharge.save()
                    messages.success(request, f'Follow-up appointment scheduled on {follow_up_date.strftime("%B %d, %Y")} at {follow_up_time.strftime("%I:%M %p")} with {follow_up_doctor.full_name}.')
                except Exception:
                    messages.error(request, 'Could not schedule follow-up appointment. Please verify doctor and time.')

            messages.success(request, f'Patient {patient.full_name} has been discharged successfully!')
            return redirect('appointments:discharge_management')

        except Exception as e:
            messages.error(request, f'Error processing discharge: {str(e)}')

    from accounts.models import Doctor
    doctors = Doctor.objects.all().order_by('user__first_name')
    return render(request, 'appointments/quick_discharge.html', {'patient': patient, 'doctors': doctors})