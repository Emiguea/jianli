from flask import Flask, render_template, redirect, url_for, flash, request, jsonify, make_response
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash
from datetime import datetime
from config import Config
from extensions import db, login_manager, mail
import re
import json
import os
import io

WEASYPRINT_AVAILABLE = False
try:
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration
    WEASYPRINT_AVAILABLE = True
except ImportError:
    pass

MAIL_AVAILABLE = False
try:
    from flask_mail import Message
    MAIL_AVAILABLE = True
except ImportError:
    pass

def is_mail_configured(app):
    return (
        app.config.get('MAIL_USERNAME') and 
        app.config.get('MAIL_PASSWORD') and 
        MAIL_AVAILABLE
    )

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'login'
    login_manager.login_message = '请先登录以访问此页面。'
    
    mail.init_app(app)
    
    @app.template_filter('safe_nl2br')
    def safe_nl2br(value):
        if value is None:
            return ''
        from markupsafe import Markup, escape
        escaped = escape(str(value))
        result = escaped.replace('\n', Markup('<br>'))
        return result
    
    @app.template_filter('json_safe')
    def json_safe(value):
        if value is None:
            return 'null'
        import json
        from markupsafe import Markup
        return Markup(json.dumps(value, ensure_ascii=False))

    with app.app_context():
        from models import User, Template, Resume, Job, Application
        db.create_all()
        init_templates()
        init_sample_jobs()

    return app

def init_templates():
    from models import Template
    if Template.query.count() == 0:
        templates = [
            Template(name='经典简约风格', description='传统专业风格，适合各类求职场景',
                    template_file='classic', is_active=True),
            Template(name='现代创意风格', description='时尚现代设计，适合创意类岗位',
                    template_file='modern', is_active=True),
            Template(name='简洁优雅风格', description='极简设计，突出核心信息',
                    template_file='elegant', is_active=True),
        ]
        for t in templates:
            db.session.add(t)
        db.session.commit()

def init_sample_jobs():
    from models import Job
    if Job.query.count() == 0:
        jobs = [
            Job(title='高级Python开发工程师', company='科技有限公司', location='北京',
                salary='25K-40K', job_type='全职',
                description='负责公司核心产品的后端开发，参与技术架构设计与优化。',
                requirements='5年以上Python开发经验，熟悉Django/Flask框架，有大型项目经验优先。',
                keywords='Python,Flask,Django,后端开发,Web开发',
                contact_email='hr@tech.com', is_active=True),
            Job(title='前端开发工程师', company='互联网科技公司', location='上海',
                salary='20K-35K', job_type='全职',
                description='负责Web前端页面开发，与后端团队协作完成产品功能。',
                requirements='熟悉Vue/React框架，熟练掌握HTML/CSS/JavaScript，有响应式开发经验。',
                keywords='前端,Vue,React,JavaScript,HTML,CSS',
                contact_email='hr@internet.com', is_active=True),
            Job(title='产品经理', company='创新科技', location='深圳',
                salary='30K-50K', job_type='全职',
                description='负责产品规划与设计，协调研发团队完成产品迭代。',
                requirements='有互联网产品经验，优秀的沟通协调能力，熟悉产品设计流程。',
                keywords='产品经理,产品设计,需求分析,产品规划',
                contact_email='hr@innovation.com', is_active=True),
        ]
        for j in jobs:
            db.session.add(j)
        db.session.commit()

app = create_app()

from models import User, Template, Resume, Job

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    templates = Template.query.filter_by(is_active=True).all()
    recent_jobs = Job.query.filter_by(is_active=True).order_by(Job.created_at.desc()).limit(6).all()
    return render_template('index.html', templates=templates, jobs=recent_jobs)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if password != confirm_password:
            flash('两次输入的密码不一致！', 'danger')
            return redirect(url_for('register'))

        if User.query.filter_by(username=username).first():
            flash('用户名已存在！', 'danger')
            return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('邮箱已被注册！', 'danger')
            return redirect(url_for('register'))

        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        flash('注册成功！请登录。', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = request.form.get('remember', False)

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=remember)
            next_page = request.args.get('next')
            flash('登录成功！', 'success')
            return redirect(next_page or url_for('index'))
        else:
            flash('用户名或密码错误！', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('已退出登录。', 'info')
    return redirect(url_for('index'))

EMAIL_REGEX = re.compile(
    r'^[a-zA-Z0-9.!#$%&\'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$'
)

def is_valid_email(email):
    if not email or len(email) > 120:
        return False
    return EMAIL_REGEX.match(email) is not None

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        
        if email:
            if not is_valid_email(email):
                flash('请输入有效的邮箱地址！', 'danger')
                return redirect(url_for('profile'))
            
            if email != current_user.email:
                if User.query.filter_by(email=email).first():
                    flash('邮箱已被使用！', 'danger')
                    return redirect(url_for('profile'))
                current_user.email = email

        new_password = request.form.get('new_password', '')
        confirm_new_password = request.form.get('confirm_new_password', '')
        
        if new_password:
            if len(new_password) < 6:
                flash('密码长度至少为6位！', 'danger')
                return redirect(url_for('profile'))
            
            if new_password != confirm_new_password:
                flash('两次输入的密码不一致！', 'danger')
                return redirect(url_for('profile'))
            
            current_user.set_password(new_password)
            flash('密码已更新！', 'success')

        db.session.commit()
        flash('个人信息已更新！', 'success')
    return render_template('profile.html')

@app.route('/resumes')
@login_required
def resumes():
    user_resumes = Resume.query.filter_by(user_id=current_user.id).order_by(Resume.updated_at.desc()).all()
    return render_template('resumes.html', resumes=user_resumes)

@app.route('/resume/create', methods=['GET', 'POST'])
@login_required
def create_resume():
    templates = Template.query.filter_by(is_active=True).all()
    if request.method == 'POST':
        title = request.form.get('title', '我的简历')
        template_id = request.form.get('template_id', 1)

        resume = Resume(
            title=title,
            user_id=current_user.id,
            template_id=template_id,
            personal_info=json.dumps({}),
            education=json.dumps([]),
            experience=json.dumps([]),
            skills=json.dumps([]),
            projects=json.dumps([]),
            certifications=json.dumps([]),
            languages=json.dumps([])
        )
        db.session.add(resume)
        db.session.commit()
        flash('简历创建成功！', 'success')
        return redirect(url_for('edit_resume', resume_id=resume.id))
    return render_template('create_resume.html', templates=templates)

@app.route('/resume/<int:resume_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_resume(resume_id):
    resume = Resume.query.get_or_404(resume_id)
    if resume.user_id != current_user.id:
        flash('您没有权限编辑此简历。', 'danger')
        return redirect(url_for('resumes'))

    templates = Template.query.filter_by(is_active=True).all()

    if request.method == 'POST':
        resume.title = request.form.get('title', resume.title)
        resume.template_id = request.form.get('template_id', resume.template_id)

        personal_info = {
            'name': request.form.get('name', ''),
            'title': request.form.get('job_title', ''),
            'phone': request.form.get('phone', ''),
            'email': request.form.get('contact_email', ''),
            'address': request.form.get('address', ''),
            'summary': request.form.get('summary', '')
        }
        resume.personal_info = json.dumps(personal_info)

        education_list = []
        edu_schools = request.form.getlist('edu_school[]')
        edu_degrees = request.form.getlist('edu_degree[]')
        edu_majors = request.form.getlist('edu_major[]')
        edu_starts = request.form.getlist('edu_start[]')
        edu_ends = request.form.getlist('edu_end[]')
        edu_descs = request.form.getlist('edu_desc[]')

        for i in range(len(edu_schools)):
            if edu_schools[i]:
                education_list.append({
                    'school': edu_schools[i],
                    'degree': edu_degrees[i],
                    'major': edu_majors[i],
                    'start_date': edu_starts[i],
                    'end_date': edu_ends[i],
                    'description': edu_descs[i]
                })
        resume.education = json.dumps(education_list)

        experience_list = []
        exp_companies = request.form.getlist('exp_company[]')
        exp_titles = request.form.getlist('exp_title[]')
        exp_starts = request.form.getlist('exp_start[]')
        exp_ends = request.form.getlist('exp_end[]')
        exp_descs = request.form.getlist('exp_desc[]')

        for i in range(len(exp_companies)):
            if exp_companies[i]:
                experience_list.append({
                    'company': exp_companies[i],
                    'title': exp_titles[i],
                    'start_date': exp_starts[i],
                    'end_date': exp_ends[i],
                    'description': exp_descs[i]
                })
        resume.experience = json.dumps(experience_list)

        skills_str = request.form.get('skills', '')
        skills_list = [s.strip() for s in skills_str.split(',') if s.strip()]
        resume.skills = json.dumps(skills_list)

        projects_list = []
        proj_names = request.form.getlist('proj_name[]')
        proj_roles = request.form.getlist('proj_role[]')
        proj_starts = request.form.getlist('proj_start[]')
        proj_ends = request.form.getlist('proj_end[]')
        proj_descs = request.form.getlist('proj_desc[]')

        for i in range(len(proj_names)):
            if proj_names[i]:
                projects_list.append({
                    'name': proj_names[i],
                    'role': proj_roles[i],
                    'start_date': proj_starts[i],
                    'end_date': proj_ends[i],
                    'description': proj_descs[i]
                })
        resume.projects = json.dumps(projects_list)

        certifications_list = []
        cert_names = request.form.getlist('cert_name[]')
        cert_issuers = request.form.getlist('cert_issuer[]')
        cert_dates = request.form.getlist('cert_date[]')

        for i in range(len(cert_names)):
            if cert_names[i]:
                certifications_list.append({
                    'name': cert_names[i],
                    'issuer': cert_issuers[i],
                    'date': cert_dates[i]
                })
        resume.certifications = json.dumps(certifications_list)

        languages_list = []
        lang_names = request.form.getlist('lang_name[]')
        lang_levels = request.form.getlist('lang_level[]')

        for i in range(len(lang_names)):
            if lang_names[i]:
                languages_list.append({
                    'name': lang_names[i],
                    'level': lang_levels[i]
                })
        resume.languages = json.dumps(languages_list)

        db.session.commit()
        flash('简历已保存！', 'success')

        if 'preview' in request.form:
            return redirect(url_for('preview_resume', resume_id=resume.id))
        if 'export' in request.form:
            return redirect(url_for('export_resume', resume_id=resume.id))

    personal_info = json.loads(resume.personal_info) if resume.personal_info else {}
    education = json.loads(resume.education) if resume.education else []
    experience = json.loads(resume.experience) if resume.experience else []
    skills = json.loads(resume.skills) if resume.skills else []
    projects = json.loads(resume.projects) if resume.projects else []
    certifications = json.loads(resume.certifications) if resume.certifications else []
    languages = json.loads(resume.languages) if resume.languages else []

    return render_template('edit_resume.html', 
                          resume=resume,
                          templates=templates,
                          personal_info=personal_info,
                          education=education,
                          experience=experience,
                          skills=skills,
                          projects=projects,
                          certifications=certifications,
                          languages=languages)

@app.route('/resume/<int:resume_id>/preview')
@login_required
def preview_resume(resume_id):
    resume = Resume.query.get_or_404(resume_id)
    if resume.user_id != current_user.id:
        flash('您没有权限查看此简历。', 'danger')
        return redirect(url_for('resumes'))

    template = Template.query.get(resume.template_id)
    template_name = template.template_file if template else 'classic'

    personal_info = json.loads(resume.personal_info) if resume.personal_info else {}
    education = json.loads(resume.education) if resume.education else []
    experience = json.loads(resume.experience) if resume.experience else []
    skills = json.loads(resume.skills) if resume.skills else []
    projects = json.loads(resume.projects) if resume.projects else []
    certifications = json.loads(resume.certifications) if resume.certifications else []
    languages = json.loads(resume.languages) if resume.languages else []

    return render_template(f'resume_templates/{template_name}.html',
                          resume=resume,
                          personal_info=personal_info,
                          education=education,
                          experience=experience,
                          skills=skills,
                          projects=projects,
                          certifications=certifications,
                          languages=languages,
                          is_preview=True)

@app.route('/resume/<int:resume_id>/export')
@login_required
def export_resume(resume_id):
    if not WEASYPRINT_AVAILABLE:
        flash('PDF导出功能需要安装WeasyPrint库。请运行: pip install WeasyPrint', 'warning')
        return redirect(url_for('preview_resume', resume_id=resume_id))

    resume = Resume.query.get_or_404(resume_id)
    if resume.user_id != current_user.id:
        flash('您没有权限导出此简历。', 'danger')
        return redirect(url_for('resumes'))

    template = Template.query.get(resume.template_id)
    template_name = template.template_file if template else 'classic'

    personal_info = json.loads(resume.personal_info) if resume.personal_info else {}
    education = json.loads(resume.education) if resume.education else []
    experience = json.loads(resume.experience) if resume.experience else []
    skills = json.loads(resume.skills) if resume.skills else []
    projects = json.loads(resume.projects) if resume.projects else []
    certifications = json.loads(resume.certifications) if resume.certifications else []
    languages = json.loads(resume.languages) if resume.languages else []

    html_content = render_template(f'resume_templates/{template_name}.html',
                                   resume=resume,
                                   personal_info=personal_info,
                                   education=education,
                                   experience=experience,
                                   skills=skills,
                                   projects=projects,
                                   certifications=certifications,
                                   languages=languages,
                                   is_preview=False)

    font_config = FontConfiguration()

    css = CSS(string='''
        @page {
            size: A4;
            margin: 0.5cm;
        }
        body {
            font-family: 'Microsoft YaHei', 'SimHei', sans-serif;
            font-size: 12px;
            line-height: 1.6;
        }
        .no-print {
            display: none !important;
        }
        .page-break {
            page-break-before: always;
        }
    ''', font_config=font_config)

    html = HTML(string=html_content)
    pdf = html.write_pdf(stylesheets=[css], font_config=font_config)

    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename={resume.title}.pdf'

    return response

@app.route('/resume/<int:resume_id>/delete', methods=['POST'])
@login_required
def delete_resume(resume_id):
    resume = Resume.query.get_or_404(resume_id)
    if resume.user_id != current_user.id:
        flash('您没有权限删除此简历。', 'danger')
        return redirect(url_for('resumes'))

    db.session.delete(resume)
    db.session.commit()
    flash('简历已删除。', 'success')
    return redirect(url_for('resumes'))

@app.route('/resume/<int:resume_id>/copy', methods=['POST'])
@login_required
def copy_resume(resume_id):
    resume = Resume.query.get_or_404(resume_id)
    if resume.user_id != current_user.id:
        flash('您没有权限复制此简历。', 'danger')
        return redirect(url_for('resumes'))

    new_resume = Resume(
        title=f'{resume.title} (副本)',
        version=resume.version + 1,
        user_id=current_user.id,
        template_id=resume.template_id,
        personal_info=resume.personal_info,
        education=resume.education,
        experience=resume.experience,
        skills=resume.skills,
        projects=resume.projects,
        certifications=resume.certifications,
        languages=resume.languages
    )
    db.session.add(new_resume)
    db.session.commit()
    flash('简历已复制为新版本！', 'success')
    return redirect(url_for('resumes'))

@app.route('/jobs')
def jobs():
    page = request.args.get('page', 1, type=int)
    keyword = request.args.get('keyword', '')

    query = Job.query.filter_by(is_active=True)

    if keyword:
        query = query.filter(
            db.or_(
                Job.title.contains(keyword),
                Job.company.contains(keyword),
                Job.description.contains(keyword),
                Job.keywords.contains(keyword)
            )
        )

    pagination = query.order_by(Job.created_at.desc()).paginate(page=page, per_page=10)
    return render_template('jobs.html', pagination=pagination, keyword=keyword)

@app.route('/job/<int:job_id>')
def job_detail(job_id):
    job = Job.query.get_or_404(job_id)
    mail_configured = is_mail_configured(app)
    
    user_resumes = []
    if current_user.is_authenticated:
        from models import Resume
        user_resumes = Resume.query.filter_by(user_id=current_user.id).order_by(Resume.updated_at.desc()).all()
    
    return render_template('job_detail.html', 
                          job=job, 
                          mail_configured=mail_configured,
                          user_resumes=user_resumes)

@app.route('/job/<int:job_id>/apply', methods=['POST'])
@login_required
def apply_job(job_id):
    from models import Resume, Application
    
    job = Job.query.get_or_404(job_id)
    
    if not is_mail_configured(app):
        return jsonify({'success': False, 'message': '邮件服务未配置'}), 400
    
    resume_id = request.form.get('resume_id')
    to_email = request.form.get('to_email') or job.contact_email
    subject = request.form.get('subject', f'简历投递 - {current_user.username}')
    cover_letter = request.form.get('cover_letter', '')
    
    if not resume_id:
        return jsonify({'success': False, 'message': '请选择要投递的简历'}), 400
    
    if not to_email:
        return jsonify({'success': False, 'message': '请输入投递邮箱'}), 400
    
    resume = Resume.query.get(resume_id)
    if not resume or resume.user_id != current_user.id:
        return jsonify({'success': False, 'message': '简历不存在或无权限'}), 404
    
    application = Application(
        user_id=current_user.id,
        job_id=job_id,
        resume_id=resume_id,
        to_email=to_email,
        subject=subject,
        cover_letter=cover_letter,
        status='sending'
    )
    db.session.add(application)
    db.session.commit()
    
    try:
        pdf_data = None
        if WEASYPRINT_AVAILABLE:
            from models import Template
            template = Template.query.get(resume.template_id)
            template_name = template.template_file if template else 'classic'
            
            personal_info = json.loads(resume.personal_info) if resume.personal_info else {}
            education = json.loads(resume.education) if resume.education else []
            experience = json.loads(resume.experience) if resume.experience else []
            skills = json.loads(resume.skills) if resume.skills else []
            projects = json.loads(resume.projects) if resume.projects else []
            certifications = json.loads(resume.certifications) if resume.certifications else []
            languages = json.loads(resume.languages) if resume.languages else []
            
            html_content = render_template(f'resume_templates/{template_name}.html',
                                           resume=resume,
                                           personal_info=personal_info,
                                           education=education,
                                           experience=experience,
                                           skills=skills,
                                           projects=projects,
                                           certifications=certifications,
                                           languages=languages,
                                           is_preview=False)
            
            font_config = FontConfiguration()
            
            css = CSS(string='''
                @page {
                    size: A4;
                    margin: 0.5cm;
                }
                body {
                    font-family: 'Microsoft YaHei', 'SimHei', sans-serif;
                    font-size: 12px;
                    line-height: 1.6;
                }
                .no-print {
                    display: none !important;
                }
            ''', font_config=font_config)
            
            html = HTML(string=html_content)
            pdf_data = html.write_pdf(stylesheets=[css], font_config=font_config)
        else:
            application.status = 'failed'
            application.error_message = 'WeasyPrint未安装，无法生成PDF'
            db.session.commit()
            return jsonify({'success': False, 'message': 'PDF导出功能未配置'}), 400
        
        if MAIL_AVAILABLE:
            msg = Message(
                subject=subject,
                recipients=[to_email],
                sender=app.config.get('MAIL_DEFAULT_SENDER') or app.config.get('MAIL_USERNAME')
            )
            
            html_body = f'''
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body {{ font-family: 'Microsoft YaHei', Arial, sans-serif; line-height: 1.6; color: #333; }}
                    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                    .header {{ background: linear-gradient(135deg, #0ea5e9, #2563eb); color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
                    .header h1 {{ margin: 0; font-size: 1.5rem; }}
                    .content {{ background: #f8fafc; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
                    .info-item {{ margin-bottom: 10px; }}
                    .info-label {{ font-weight: 600; color: #475569; }}
                    .cover-letter {{ background: white; padding: 15px; border-radius: 6px; border-left: 3px solid #0ea5e9; }}
                    .footer {{ text-align: center; color: #64748b; font-size: 0.85rem; padding-top: 20px; border-top: 1px solid #e2e8f0; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h1>📄 简历投递</h1>
                    </div>
                    <div class="content">
                        <div class="info-item">
                            <span class="info-label">求职者：</span> {current_user.username}
                        </div>
                        <div class="info-item">
                            <span class="info-label">投递职位：</span> {job.title}
                        </div>
                        <div class="info-item">
                            <span class="info-label">投递公司：</span> {job.company}
                        </div>
                        <div class="info-item">
                            <span class="info-label">发送时间：</span> {datetime.now().strftime('%Y-%m-%d %H:%M')}
                        </div>
                    </div>
            '''
            
            if cover_letter:
                html_body += f'''
                    <div class="content">
                        <h4 style="margin-top: 0; color: #1e293b;">求职信：</h4>
                        <div class="cover-letter">
                            {cover_letter.replace(chr(10), '<br>')}
                        </div>
                    </div>
                '''
            
            html_body += f'''
                    <div class="footer">
                        <p>此简历由「简历定制系统」自动发送</p>
                        <p>简历PDF已作为附件添加，请查收</p>
                    </div>
                </div>
            </body>
            </html>
            '''
            
            msg.html = html_body
            
            if pdf_data:
                msg.attach(
                    filename=f'{resume.title}.pdf',
                    content_type='application/pdf',
                    data=pdf_data
                )
            
            mail.send(msg)
            
            application.status = 'sent'
            db.session.commit()
            
            return jsonify({'success': True, 'message': '简历投递成功'})
        else:
            application.status = 'failed'
            application.error_message = 'Flask-Mail未安装'
            db.session.commit()
            return jsonify({'success': False, 'message': '邮件服务未配置'}), 400
            
    except Exception as e:
        application.status = 'failed'
        application.error_message = str(e)
        db.session.commit()
        return jsonify({'success': False, 'message': f'发送失败: {str(e)}'}), 500

@app.route('/applications')
@login_required
def applications():
    from models import Application, Job, Resume
    
    user_applications = Application.query.filter_by(
        user_id=current_user.id
    ).order_by(Application.sent_at.desc()).all()
    
    applications_with_details = []
    for app in user_applications:
        job = Job.query.get(app.job_id)
        resume = Resume.query.get(app.resume_id)
        applications_with_details.append({
            'application': app,
            'job': job,
            'resume': resume
        })
    
    return render_template('applications.html', applications=applications_with_details)

@app.route('/application/<int:application_id>/resend', methods=['POST'])
@login_required
def resend_application(application_id):
    from models import Application, Resume, Job
    
    application = Application.query.get_or_404(application_id)
    
    if application.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权限操作'}), 403
    
    if not is_mail_configured(app):
        return jsonify({'success': False, 'message': '邮件服务未配置'}), 400
    
    resume = Resume.query.get(application.resume_id)
    job = Job.query.get(application.job_id)
    
    if not resume:
        return jsonify({'success': False, 'message': '简历已被删除'}), 400
    
    try:
        pdf_data = None
        if WEASYPRINT_AVAILABLE:
            from models import Template
            template = Template.query.get(resume.template_id)
            template_name = template.template_file if template else 'classic'
            
            personal_info = json.loads(resume.personal_info) if resume.personal_info else {}
            education = json.loads(resume.education) if resume.education else []
            experience = json.loads(resume.experience) if resume.experience else []
            skills = json.loads(resume.skills) if resume.skills else []
            projects = json.loads(resume.projects) if resume.projects else []
            certifications = json.loads(resume.certifications) if resume.certifications else []
            languages = json.loads(resume.languages) if resume.languages else []
            
            html_content = render_template(f'resume_templates/{template_name}.html',
                                           resume=resume,
                                           personal_info=personal_info,
                                           education=education,
                                           experience=experience,
                                           skills=skills,
                                           projects=projects,
                                           certifications=certifications,
                                           languages=languages,
                                           is_preview=False)
            
            font_config = FontConfiguration()
            
            css = CSS(string='''
                @page {
                    size: A4;
                    margin: 0.5cm;
                }
                body {
                    font-family: 'Microsoft YaHei', 'SimHei', sans-serif;
                    font-size: 12px;
                    line-height: 1.6;
                }
                .no-print {
                    display: none !important;
                }
            ''', font_config=font_config)
            
            html = HTML(string=html_content)
            pdf_data = html.write_pdf(stylesheets=[css], font_config=font_config)
        else:
            application.status = 'failed'
            application.error_message = 'WeasyPrint未安装，无法生成PDF'
            db.session.commit()
            return jsonify({'success': False, 'message': 'PDF导出功能未配置'}), 400
        
        if MAIL_AVAILABLE:
            msg = Message(
                subject=application.subject or f'简历投递 - {current_user.username}',
                recipients=[application.to_email],
                sender=app.config.get('MAIL_DEFAULT_SENDER') or app.config.get('MAIL_USERNAME')
            )
            
            html_body = f'''
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body {{ font-family: 'Microsoft YaHei', Arial, sans-serif; line-height: 1.6; color: #333; }}
                    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                    .header {{ background: linear-gradient(135deg, #0ea5e9, #2563eb); color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
                    .header h1 {{ margin: 0; font-size: 1.5rem; }}
                    .content {{ background: #f8fafc; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
                    .info-item {{ margin-bottom: 10px; }}
                    .info-label {{ font-weight: 600; color: #475569; }}
                    .cover-letter {{ background: white; padding: 15px; border-radius: 6px; border-left: 3px solid #0ea5e9; }}
                    .footer {{ text-align: center; color: #64748b; font-size: 0.85rem; padding-top: 20px; border-top: 1px solid #e2e8f0; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h1>📄 简历投递</h1>
                    </div>
                    <div class="content">
                        <div class="info-item">
                            <span class="info-label">求职者：</span> {current_user.username}
                        </div>
            '''
            
            if job:
                html_body += f'''
                        <div class="info-item">
                            <span class="info-label">投递职位：</span> {job.title}
                        </div>
                        <div class="info-item">
                            <span class="info-label">投递公司：</span> {job.company}
                        </div>
                '''
            
            html_body += f'''
                        <div class="info-item">
                            <span class="info-label">发送时间：</span> {datetime.now().strftime('%Y-%m-%d %H:%M')}
                        </div>
                    </div>
            '''
            
            if application.cover_letter:
                html_body += f'''
                    <div class="content">
                        <h4 style="margin-top: 0; color: #1e293b;">求职信：</h4>
                        <div class="cover-letter">
                            {application.cover_letter.replace(chr(10), '<br>')}
                        </div>
                    </div>
                '''
            
            html_body += f'''
                    <div class="footer">
                        <p>此简历由「简历定制系统」自动发送</p>
                        <p>简历PDF已作为附件添加，请查收</p>
                    </div>
                </div>
            </body>
            </html>
            '''
            
            msg.html = html_body
            
            if pdf_data:
                msg.attach(
                    filename=f'{resume.title}.pdf',
                    content_type='application/pdf',
                    data=pdf_data
                )
            
            mail.send(msg)
            
            application.status = 'sent'
            application.sent_at = datetime.utcnow()
            application.error_message = None
            db.session.commit()
            
            return jsonify({'success': True, 'message': '重新发送成功'})
        else:
            application.status = 'failed'
            application.error_message = 'Flask-Mail未安装'
            db.session.commit()
            return jsonify({'success': False, 'message': '邮件服务未配置'}), 400
            
    except Exception as e:
        application.status = 'failed'
        application.error_message = str(e)
        db.session.commit()
        return jsonify({'success': False, 'message': f'发送失败: {str(e)}'}), 500

@app.route('/job/post', methods=['GET', 'POST'])
@login_required
def post_job():
    if request.method == 'POST':
        job = Job(
            title=request.form.get('title', ''),
            company=request.form.get('company', ''),
            location=request.form.get('location', ''),
            salary=request.form.get('salary', ''),
            job_type=request.form.get('job_type', ''),
            description=request.form.get('description', ''),
            requirements=request.form.get('requirements', ''),
            keywords=request.form.get('keywords', ''),
            contact_email=request.form.get('contact_email', ''),
            is_active=True
        )
        db.session.add(job)
        db.session.commit()
        flash('职位发布成功！', 'success')
        return redirect(url_for('jobs'))
    return render_template('post_job.html')

@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_server_error(e):
    db.session.rollback()
    return render_template('500.html'), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
