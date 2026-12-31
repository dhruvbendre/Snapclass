import bcrypt
from postgrest.exceptions import APIError
from src.database.config import get_supabase

def hash_pass(pwd):
    return bcrypt.hashpw(pwd.encode(),bcrypt.gensalt()).decode()

def check_pass(pwd,hashed):
    return bcrypt.checkpw(pwd.encode(),hashed.encode())

def check_teacher_exists(username):
    response = (
        get_supabase().table("teachers")
        .select("username")
        .eq("username", username)
        .execute()
    )
    return len(response.data) > 0

def create_teacher(username,password,name):
    data = {"username":username,"password":hash_pass(password),"name":name}
    response = get_supabase().table("teachers").insert(data).execute()
    return response.data

def teacher_login(username,password):
    response = get_supabase().table("teachers").select("teacher_id,username,password,name").eq("username",username).execute()
    if response.data:
        teacher = response.data[0]
        if check_pass(password,teacher.pop("password")):
            return teacher
    return None

def get_face_profiles():
    response = get_supabase().table("students").select("student_id,face_embeddings").execute()
    return response.data

def get_student(student_id):
    response = get_supabase().table("students").select("student_id,name").eq("student_id",student_id).execute()
    return response.data[0] if response.data else None

def create_students(new_name,face_embedding=None,voice_embedding=None):
    data = {'name':new_name,'face_embeddings':face_embedding,'voice_embeddingd':voice_embedding}
    response = get_supabase().table('students').insert(data).execute()
    return response.data

def create_subject(subject_code,name,section,teacher_id):
    data = {"subject_code":subject_code,"name":name,"section":section,"teacher_id":teacher_id}
    response = get_supabase().table('subjects').insert(data).execute()
    return response.data

def get_teacher_subjects(teacher_id):
    response = get_supabase().table("subjects").select("*,subject_students(count),attendance_logs(timestamp)").eq("teacher_id",teacher_id).execute()
    subjects = response.data

    for sub in subjects:
        sub['total_students'] = sub.get("subject_students",[{}])[0].get('count',0) if sub.get('subject_students')else 0
        attendance = sub.get('attendance_logs',[])
        unique_sessions = len(set(log['timestamp'] for log in attendance))
        sub['total_classes'] = unique_sessions

        sub.pop("subject_students",None)
        sub.pop("attendance_logs",None)

    return subjects

def enroll_student_to_subject(student_id,subject_id):
    data = {"student_id":student_id,"subject_id":subject_id}
    response = get_supabase().table("subject_students").insert(data).execute()
    return response.data

def unenroll_student_from_subject(student_id,subject_id):
    response = get_supabase().table("subject_students").delete().eq("student_id",student_id).eq("subject_id",subject_id).execute()
    return response.data

def get_student_subjects(student_id):
    res = get_supabase().table("subject_students").select("*,subjects(*)").eq("student_id",student_id).execute()
    return res.data

def get_student_sttendance(student_id):
    res = get_supabase().table("attendance_logs").select("*,subjects(*)").eq("student_id",student_id).execute()
    return res.data

def was_present(log):
    return bool(log.get('is_present', log.get('ispresent')))

def create_attendance(logs):
    # The code has used both "is_present" and "ispresent" for this column, so save under
    # whichever one the table has. Nothing is written when the first insert is refused.
    try:
        response = get_supabase().table('attendance_logs').insert(logs).execute()
    except APIError as e:
        if e.code != "PGRST204":  # PGRST204: no such column
            raise
        logs = [{("ispresent" if k == "is_present" else k): v for k, v in log.items()} for log in logs]
        response = get_supabase().table('attendance_logs').insert(logs).execute()
    return response.data

def get_attendance_for_teacher(teacher_id):
    response = get_supabase().table('attendance_logs').select("*, subjects!inner(*)").eq('subjects.teacher_id', teacher_id).execute()
    return response.data
