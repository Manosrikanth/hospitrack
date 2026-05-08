# HospiTrack - Hospital Management System

A comprehensive hospital management system built with Django for college project demonstration. This system provides role-based access control and specialized workflow management for hospital operations.

## 🏥 System Overview

HospiTrack is designed to manage the complete workflow of a hospital with three main user roles:
- **Admin**: Complete hospital oversight and management
- **Doctor**: Patient management and specialist nurse supervision  
- **Nurse**: Activity logging, bed management, and patient care

## 🚀 Key Features

### 1. Role-Based Access Control
- **Admin Dashboard**: Hospital-wide statistics, staff management, leave approvals
- **Doctor Dashboard**: Patient care, specialist nurse supervision, medical records
- **Nurse Dashboard**: Activity logging, bed updates, patient condition reporting

### 2. Specialist Doctor-Nurse Management
- Specialist doctors manage only nurses with matching specializations
- Nurses report activities to their supervising specialist doctor
- Admin can view all activities across all specializations
- Automatic assignment based on specialization matching

### 3. Comprehensive Leave Management
- Multiple leave types (sick, vacation, emergency, personal, maternity)
- Approval workflow: Nurses → Doctor + Admin, Doctors → Admin
- Real-time notifications and status tracking
- Filter by status, user type, and date

### 4. Nurse Activity Tracking
- **Activity Types**: Vital signs, medication administration, bed updates, patient care
- **Detailed Logging**: Patient-specific activities with timestamps
- **Supervisor Notifications**: Automatic alerts to supervising doctors
- **Admin Oversight**: View all activities by specialization

### 5. Hospital Management
- **Inventory Management**: Medical supplies, equipment, stock monitoring
- **Lab Test Management**: Test ordering, status tracking, cost management
- **Prescription System**: Electronic prescriptions with medication tracking
- **Emergency Contacts**: Critical contact information management

### 6. Advanced Filtering & Search
- Filter staff by specialization, duty status, department
- Search patients by ID, name, phone, email
- Filter activities by type, date, nurse, specialization
- Advanced query building for complex searches

## 🛠️ Technical Stack

- **Backend**: Django 5.2.4
- **Database**: SQLite (development) / PostgreSQL (production ready)
- **Frontend**: HTML5, Tailwind CSS, JavaScript
- **Icons**: Font Awesome 6.0
- **Authentication**: Django's built-in authentication system

## 📋 Models & Database Structure

### Core Models
- **User**: Extended Django user with role-based permissions
- **Doctor**: Medical specialization, consultation fees, license management
- **Nurse**: Specialization alignment, shift management, supervisor assignment
- **Patient**: Complete patient information and medical history

### Management Models
- **LeaveRequest**: Comprehensive leave management with approval workflow
- **NurseActivity**: Detailed activity logging with patient/bed associations
- **Inventory**: Hospital supplies and equipment management
- **LabTest**: Laboratory test ordering and tracking
- **Prescription**: Electronic prescription management

## 🎯 Specialization-Based Workflow

### Doctor Specializations
- Cardiology, Neurology, Orthopedics, Pediatrics, General Medicine
- ENT, Psychiatry, Pulmonology, Nephrology, Hepatology

### Nurse Specializations
- Cardiac Nursing, Neuro Nursing, Orthopedic Nursing
- Pediatric Nursing, General Nursing, Surgical Nursing

### Workflow Example
1. **Cardiologist** supervises **Cardiac Nurses**
2. **Cardiac Nurse** logs patient vital signs
3. **Cardiologist** receives notification of activity
4. **Admin** can view all cardiac department activities
5. **Nurse** requests leave → **Cardiologist** + **Admin** approval

## 🚀 Installation & Setup

### Prerequisites
- Python 3.8+
- Django 5.2.4
- Git

### Installation Steps

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd Hospitrack
   ```

2. **Create virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install django crispy-forms crispy-tailwind
   ```

4. **Run migrations**
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```

5. **Create superuser**
   ```bash
   python manage.py createsuperuser
   ```

6. **Run the server**
   ```bash
   python manage.py runserver
   ```

7. **Access the application**
   - Open browser to `http://127.0.0.1:8000`
   - Login with superuser credentials

## 🧪 Testing

Run the feature test script to verify all functionality:

```bash
python test_features.py
```

This will test:
- Model relationships
- Specialization matching
- Duty status tracking
- Sample data creation

## 📱 User Interface

### Admin Dashboard Features
- Hospital-wide statistics and KPIs
- Staff management with filtering
- Leave request approvals
- Patient search and management
- Inventory and lab test oversight

### Doctor Dashboard Features
- Today's appointments and schedule
- Specialist nurse team overview
- Recent nurse activities from team
- Patient management tools
- Leave request management

### Nurse Dashboard Features
- Department bed status overview
- Activity logging interface
- Patient care updates
- Leave request submission

## 🔐 Security Features

- Role-based access control
- User authentication and authorization
- Data validation and sanitization
- CSRF protection
- Secure password handling

## 📊 Reporting & Analytics

- Staff duty status reports
- Leave request analytics
- Nurse activity summaries
- Inventory stock reports
- Patient registration trends

## 🎓 Educational Value

This project demonstrates:
- **Database Design**: Complex relationships and normalization
- **Web Development**: Full-stack Django application
- **User Experience**: Role-based interface design
- **Business Logic**: Real-world hospital workflow implementation
- **Security**: Authentication and authorization systems

## 🔧 Configuration

### Hospital Settings
- Basic hospital information
- Operating hours and policies
- Department structure
- Emergency contact management

### System Settings
- Notification preferences
- User role permissions
- Inventory thresholds
- Leave policies

## 📞 Support & Documentation

- **Features Summary**: See `FEATURES_SUMMARY.md`
- **Test Script**: Run `test_features.py`
- **Emergency Contacts**: Available in admin panel

## 🏆 Project Highlights

✅ **Complete Hospital Workflow**: From patient registration to discharge
✅ **Specialist Management**: Doctor-nurse specialization matching
✅ **Real-time Notifications**: Leave requests and activity updates
✅ **Comprehensive Filtering**: Advanced search and filter capabilities
✅ **Responsive Design**: Mobile-friendly interface
✅ **Data Integrity**: Proper validation and error handling
✅ **Scalable Architecture**: Modular Django app structure

## 📈 Future Enhancements

- Mobile application development
- Integration with medical devices
- Advanced reporting and analytics
- Telemedicine capabilities
- Insurance and billing management

---

**Developed for College Project Demonstration**
*A comprehensive hospital management system showcasing modern web development practices and real-world application design.*