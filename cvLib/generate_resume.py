#!/usr/bin/env python3
"""Resume Generator - Creates a modern 2-column resume PDF from details.md
Modern layout matching resume_modern.html with sidebar and main content
2-column design with blue accents and proper fonts
Requires: pip install reportlab
"""

import re
import sys
from pathlib import Path
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.pdfgen.canvas import Canvas


def parse_markdown_details(file_path):
    """Parse the details.md file and extract resume information"""
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    details = {
        'personal': {},
        'summary': '',
        'core_skills': [],
        'libraries': [],
        'tools_skills': [],
        'secondary_skills': [],
        'certifications': [],
        'education': [],
        'experience': []
    }
    
    # Parse Personal Information
    personal_match = re.search(r'## Personal Information\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if personal_match:
        personal_section = personal_match.group(1)
        details['personal']['name'] = extract_value(personal_section, 'Name')
        details['personal']['full_name'] = extract_value(personal_section, 'Full Name')
        details['personal']['mobile'] = extract_value(personal_section, 'Mobile')
        details['personal']['email'] = extract_value(personal_section, 'Email')
        details['personal']['title'] = extract_value(personal_section, 'Professional Title')
        details['personal']['linkedin'] = extract_value(personal_section, 'LinkedIn')
        details['personal']['leetcode'] = extract_value(personal_section, 'LeetCode')
    
    # Parse Professional Summary
    summary_match = re.search(r'## Professional Summary\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if summary_match:
        details['summary'] = summary_match.group(1).strip()
    
    # Parse Libraries and Frameworks
    lib_match = re.search(r'## Libraries and Frameworks\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if lib_match:
        details['libraries'] = parse_list(lib_match.group(1))
    else:
        details['libraries'] = []
    
    # Parse Core Skills
    core_match = re.search(r'## Core Skills\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if core_match:
        details['core_skills'] = parse_list(core_match.group(1))
    
    # Parse Tools & CI/CD
    tools_match = re.search(r'## Tools & CI/CD\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if tools_match:
        details['tools_skills'] = parse_list(tools_match.group(1))
    
    # Parse Secondary Skills
    secondary_match = re.search(r'## Secondary Skills\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if secondary_match:
        details['secondary_skills'] = parse_list(secondary_match.group(1))
    
    # Parse Certifications
    cert_match = re.search(r'## Certifications\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if cert_match:
        details['certifications'] = parse_list(cert_match.group(1))
    
    # Parse Education
    edu_section = re.search(r'## Education\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if edu_section:
        edu_text = edu_section.group(1)
        # More flexible regex to handle various indentation patterns
        edu_items = re.findall(r'- degree:\s*(.*?)\n\s*school:\s*(.*?)\n\s*year:\s*(.*?)(?=\n- degree:|$)', edu_text, re.MULTILINE)
        for degree, school, year in edu_items:
            details['education'].append({
                'degree': degree.strip(),
                'school': school.strip(),
                'year': year.strip()
            })
    
    # Parse Experience
    exp_section = re.search(r'## Experience\n(.*?)(?=## |\Z)', content, re.DOTALL)
    if exp_section:
        exp_text = exp_section.group(1)
        positions = re.findall(
            r'- position: (.*?)\n\s+company: (.*?)\n\s+dates: (.*?)\n\s+achievements:\n(.*?)(?=\n- position:\s|$)',
            exp_text,
            re.DOTALL
        )
        for position, company, dates, achievements in positions:
            achievements_list = parse_list(achievements)
            details['experience'].append({
                'position': position.strip(),
                'company': company.strip(),
                'dates': dates.strip(),
                'achievements': achievements_list
            })
    
    return details


def extract_value(text, key):
    """Extract a value from markdown key-value format"""
    pattern = f'- {key}: (.*?)(?=\n|$)'
    match = re.search(pattern, text)
    return match.group(1).strip() if match else ''


def parse_list(text):
    """Parse a markdown list into Python list"""
    items = re.findall(r'- (.*?)(?=\n|$)', text)
    return [item.strip() for item in items if item.strip()]


def generate_modern_pdf(details, output_file):
    """Generate modern 2-column PDF resume"""
    
    # Create PDF with minimal margins for fitting content on one page
    name = details['personal'].get('name', 'Resume')
    doc = SimpleDocTemplate(str(output_file), pagesize=A4,
                           leftMargin=0.08*inch, rightMargin=0.08*inch,
                           topMargin=0.08*inch, bottomMargin=0.08*inch,
                           title=f"{name} - CV",
                           author=name)
    
    styles = getSampleStyleSheet()
    
    # Sidebar styles (white text on purple background)
    sidebar_name = ParagraphStyle(
        'SidebarName',
        parent=styles['Heading1'],
        fontSize=16,
        fontName='Helvetica-Bold',
        textColor=colors.white,
        spaceAfter=1,
        alignment=TA_LEFT
    )
    
    sidebar_full_name = ParagraphStyle(
        'SidebarFullName',
        parent=styles['Normal'],
        fontSize=11,
        fontName='Helvetica',
        textColor=colors.HexColor('#f0f0f0'),
        spaceAfter=5,
        alignment=TA_LEFT,
        leading=10
    )
    
    sidebar_title = ParagraphStyle(
        'SidebarTitle',
        parent=styles['Normal'],
        fontSize=10,
        fontName='Helvetica',
        textColor=colors.HexColor('#f0f0f0'),
        spaceAfter=6,
        alignment=TA_LEFT,
        leading=9
    )
    
    sidebar_section_heading = ParagraphStyle(
        'SidebarHeading',
        parent=styles['Normal'],
        fontSize=8,
        fontName='Helvetica-Bold',
        textColor=colors.white,
        spaceAfter=3,
        spaceBefore=5,
        leading=9
    )
    
    sidebar_skill = ParagraphStyle(
        'SidebarSkill',
        parent=styles['Normal'],
        fontSize=8,
        fontName='Helvetica',
        textColor=colors.white,
        spaceAfter=1,
        alignment=TA_LEFT,
        leading=9
    )
    
    # Main content styles
    section_heading = ParagraphStyle(
        'MainHeading',
        parent=styles['Heading2'],
        fontSize=11,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#667eea'),
        spaceAfter=4,
        spaceBefore=2,
        leftIndent=0,
        leading=12
    )
    
    summary_text = ParagraphStyle(
        'Summary',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        textColor=colors.HexColor('#2c3e50'),
        spaceAfter=6,
        alignment=TA_JUSTIFY,
        leading=10
    )
    
    job_position = ParagraphStyle(
        'JobPosition',
        parent=styles['Normal'],
        fontSize=10,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#2c3e50'),
        spaceAfter=2
    )
    
    job_company = ParagraphStyle(
        'JobCompany',
        parent=styles['Normal'],
        fontSize=9.5,
        fontName='Helvetica-Oblique',
        textColor=colors.HexColor('#667eea'),
        spaceAfter=1
    )
    
    job_bullet = ParagraphStyle(
        'JobBullet',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        textColor=colors.HexColor('#2c3e50'),
        spaceAfter=1,
        leftIndent=10,
        leading=10
    )
    
    edu_text = ParagraphStyle(
        'EduText',
        parent=styles['Normal'],
        fontSize=9.5,
        fontName='Helvetica',
        textColor=colors.HexColor('#2c3e50'),
        spaceAfter=4,
        leading=11
    )
    
    # Build sidebar content
    sidebar_content = []
    
    sidebar_name_text = name
    sidebar_content.append(Paragraph(sidebar_name_text, sidebar_name))
    
    # Add full name in brackets
    full_name = details['personal'].get('full_name', '')
    if full_name:
        sidebar_content.append(Paragraph(f"({full_name})", sidebar_full_name))
    
    title = details['personal'].get('title', '')
    sidebar_content.append(Paragraph(title, sidebar_title))
    
    # Contact
    sidebar_content.append(Paragraph("<u>CONTACT</u>", sidebar_section_heading))
    mobile = details['personal'].get('mobile', '')
    sidebar_content.append(Paragraph(f"<b>Mobile</b><br/>{mobile}", sidebar_skill))
    
    email = details['personal'].get('email', '')
    sidebar_content.append(Paragraph(f"<b>Email</b><br/>{email}", sidebar_skill))
    
    linkedin = details['personal'].get('linkedin', '')
    if linkedin:
        sidebar_content.append(Paragraph(f'<b>LinkedIn</b> <a href="{linkedin}" color="#f0f0f0">View Profile</a>', sidebar_skill))
    
    leetcode = details['personal'].get('leetcode', '')
    if leetcode:
        sidebar_content.append(Paragraph(f'<b>LeetCode</b> <a href="{leetcode}" color="#f0f0f0">View Profile</a>', sidebar_skill))
    
    # Core Skills
    sidebar_content.append(Paragraph("<u>CORE SKILLS</u>", sidebar_section_heading))
    for skill in details['core_skills']:
        sidebar_content.append(Paragraph(f"• {skill}", sidebar_skill))
    
    # Libraries and Frameworks
    if details['libraries']:
        sidebar_content.append(Paragraph("<u>LIBRARIES & FRAMEWORKS</u>", sidebar_section_heading))
        for lib in details['libraries']:
            sidebar_content.append(Paragraph(f"• {lib}", sidebar_skill))
    
    # Tools
    sidebar_content.append(Paragraph("<u>TOOLS & CI/CD</u>", sidebar_section_heading))
    for tool in details['tools_skills']:
        sidebar_content.append(Paragraph(f"• {tool}", sidebar_skill))
    
    # Secondary Skills
    if details['secondary_skills']:
        sidebar_content.append(Paragraph("<u>SECONDARY SKILLS</u>", sidebar_section_heading))
        for skill in details['secondary_skills']:
            sidebar_content.append(Paragraph(f"• {skill}", sidebar_skill))
    
    # Certifications
    if details['certifications']:
        sidebar_content.append(Paragraph("<u>CERTIFICATIONS</u>", sidebar_section_heading))
        for cert in details['certifications']:
            # Check if cert has a URL (format: "Cert Name: URL")
            if ':' in cert and 'http' in cert:
                cert_parts = cert.split(': ', 1)
                cert_name = cert_parts[0].strip()
                cert_url = cert_parts[1].strip()
                sidebar_content.append(Paragraph(f'• {cert_name} <a href="{cert_url}" color="#f0f0f0">View</a>', sidebar_skill))
            else:
                sidebar_content.append(Paragraph(f"• {cert}", sidebar_skill))
    
    # Build main content
    main_content = []
    
    # Professional Summary
    main_content.append(Paragraph("<font color='#667eea'>▌</font> PROFILE", section_heading))
    main_content.append(Paragraph(details['summary'], summary_text))
    main_content.append(Spacer(1, 0.04*inch))
    
    # Education (placed before experience to prevent Workday parsing issues)
    main_content.append(Paragraph("<font color='#667eea'>▌</font> EDUCATION", section_heading))
    for edu in details['education']:
        degree = edu.get('degree', '')
        school = edu.get('school', '')
        year = edu.get('year', '')
        edu_text_content = f"<b>{degree}</b> — {school} ({year})"
        main_content.append(Paragraph(edu_text_content, edu_text))
    
    main_content.append(Spacer(1, 0.04*inch))
    
    # Professional Experience
    main_content.append(Paragraph("<font color='#667eea'>▌</font> PROFESSIONAL EXPERIENCE", section_heading))
    for i, exp in enumerate(details['experience']):
        main_content.append(Paragraph(exp['position'], job_position))
        main_content.append(Paragraph(f"{exp['company']} | {exp['dates']}", job_company))
        
        for achievement in exp['achievements']:
            main_content.append(Paragraph(f"• {achievement}", job_bullet))
        
        if i < len(details['experience']) - 1:
            main_content.append(Spacer(1, 0.03*inch))
    
    main_content.append(Spacer(1, 0.03*inch))
    
    # Create two-column table
    # Table with two columns: sidebar (30%) and main (70%)
    table_data = [[sidebar_content, main_content]]
    
    table = Table(
        table_data,
        colWidths=[2.2*inch, 4.8*inch],  # Sidebar width, Main content width
        rowHeights=None
    )
    
    # Apply table styling
    table.setStyle(TableStyle([
        # Sidebar styling - darker background
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#764ba2')),
        ('VALIGN', (0, 0), (0, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (0, -1), 6),
        ('RIGHTPADDING', (0, 0), (0, -1), 6),
        ('TOPPADDING', (0, 0), (0, -1), 8),
        ('BOTTOMPADDING', (0, 0), (0, -1), 8),
        
        # Main content styling
        ('VALIGN', (1, 0), (1, -1), 'TOP'),
        ('LEFTPADDING', (1, 0), (1, -1), 6),
        ('RIGHTPADDING', (1, 0), (1, -1), 6),
        ('TOPPADDING', (1, 0), (1, -1), 8),
        ('BOTTOMPADDING', (1, 0), (1, -1), 8),
        
        # 2pt border around entire table - light gray
        ('GRID', (0, 0), (-1, -1), 2, colors.HexColor('#cccccc')),
    ]))
    
    # Build PDF
    story = [table]
    doc.build(story)


def main():
    """Main function to generate PDF resume"""
    
    # Define file paths
    script_dir = Path(__file__).parent
    details_file = script_dir / 'details.md'
    output_file = script_dir / 'resume.pdf'
    
    # Check if details.md exists
    if not details_file.exists():
        print(f"Error: {details_file} not found!")
        print("Please create a details.md file in the same directory as this script.")
        sys.exit(1)
    
    try:
        print(f"Reading details from: {details_file}")
        details = parse_markdown_details(details_file)
        
        print("Generating modern 2-column resume PDF...")
        generate_modern_pdf(details, output_file)
        
        print(f"✓ Resume successfully created: {output_file}")
        
    except ImportError as e:
        print(f"Error: Missing required library - {e}")
        print("Please install dependencies with: pip install -r requirements.txt")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
