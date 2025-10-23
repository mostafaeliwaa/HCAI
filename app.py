import streamlit as st
from PIL import Image
import pytesseract
from gtts import gTTS
import os
import io
import json

# --- IMPORTS FOR FILE HANDLING ---
import pdfplumber
import docx
from pptx import Presentation
# ---------------------------------

# --- 1. SET PAGE CONFIG MUST BE THE FIRST STREAMLIT COMMAND ---
st.set_page_config(
    page_title="Dyslexia-Friendly Reader Tool",
    layout="wide",
    initial_sidebar_state="expanded" 
)

# --- AI & TESSERACT SETUP ---
try:
    from transformers import pipeline
except ImportError:
    st.error("Error: The 'transformers' library could not be imported. AI features disabled.")
    def pipeline(*args, **kwargs):
        return lambda x, **kw: [{'summary_text': 'AI Summarization failed due to missing dependencies.'}]

# --- TESSERACT PATH FIX: CRITICAL FOR OCR ---
try:
    # CLOUD PATH: This is the correct location for tesseract installed via packages.txt
    tesseract_path = r'/usr/bin/tesseract' 
    
    # LOCAL WINDOWS PATH: Uncomment and set if running on your local Windows machine for testing
    # if os.name == 'nt': 
    #     tesseract_path = r'C:\Program Files\Tesseract-OCR\tesseract.exe' 
    
    if tesseract_path and os.path.exists(tesseract_path):
        pytesseract.pytesseract.tesseract_cmd = tesseract_path
    elif os.name != 'nt':
        # Provide a specific warning for the cloud context if the path check fails (though it shouldn't once packages.txt is deployed)
        st.warning("OCR Warning: Tesseract program path is not confirmed. Ensure 'packages.txt' is deployed.")
    
except Exception:
    pass 

@st.cache_resource
def load_summarizer():
    return pipeline(
        "summarization", 
        model="t5-small",
        device=-1,  # Use -1 for CPU (PyTorch backend)
        framework='pt'
    )

try:
    summarizer = load_summarizer()
except Exception as e:
    summarizer = lambda x, **kwargs: [{'summary_text': 'AI feature unavailable.'}]


# Define settings and constants
DEFAULT_SETTINGS = {
    'font': 'Arial',
    'size': 18,
    'lspace': 0, 
    'wspace': 0.1, 
    'lineh': 1.5,
    'colors': 'Dark on Light Gray' 
}

FONTS = ['OpenDyslexic', 'Arial', 'Verdana', 'Comic Sans']

COLORS = {
    'Light on Dark Gray': ('#FFFFFF', '#1A1A1A'),
    'Dark on Light Gray': ('#000000', '#F0F2F6'),
    'Yellow on Dark Blue': ('#FFFF00', '#000080')
}

# --- File Extraction Function ---
def extract_text_from_file(uploaded_file):
    file_extension = uploaded_file.name.split('.')[-1].lower()
    file_content = io.BytesIO(uploaded_file.read())
    text = ""
    
    if file_extension == 'txt':
        text = file_content.read().decode("utf-8")
    elif file_extension == 'pdf':
        try:
            with pdfplumber.open(file_content) as pdf:
                for page in pdf.pages:
                    text += page.extract_text() + "\n\n"
        except Exception:
            st.error("Error reading PDF. The file may be image-only or corrupted.")
    elif file_extension in ['docx', 'doc']:
        try:
            doc = docx.Document(file_content)
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
        except Exception:
            st.error("Error reading DOCX file.")
    elif file_extension in ['pptx', 'ppt']:
        try:
            prs = Presentation(file_content)
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text"):
                        text += shape.text + "\n"
        except Exception:
            st.error("Error reading PPTX file.")
    else:
        st.error(f"Unsupported file format: {file_extension}")
        
    return text.strip()

# --- Core Functions (Styles and TTS) ---

def apply_custom_styles(settings):
    """Generates custom CSS for text formatting and background color."""
    text_color, bg_color = COLORS.get(settings['colors'])
    
    css = f"""
    <style>
    /* HIDE STREAMLIT CHROME & SET GLOBAL BACKGROUND */
    #MainMenu {{visibility: hidden;}}
    footer {{visibility: hidden;}}
    header {{visibility: hidden;}}
    
    .stApp {{
        background-color: {bg_color};
    }}
    
    /* Custom Styling for Headers/Text */
    h1, h2, h3, h4, .st-emotion-cache-1j0t8wa, .st-emotion-cache-vk3x99 {{
        color: #000000;
    }}

    /* Main Reading Text Block Styling */
    .dyslexia-text {{
        font-family: "{settings['font']}", sans-serif;
        font-size: {settings['size']}px;
        color: {text_color};
        line-height: {settings['lineh']}em; 
        word-spacing: {settings['wspace']}em;
        letter-spacing: {settings['lspace']}em; 
        padding: 10px;
        border-radius: 5px;
        white-space: pre-wrap;
    }}
    
    /* Styling Streamlit Widgets for a unified look */
    .stButton>button {{
        width: 100%;
        background-color: #000000;
        color: #FFFFFF;
        font-weight: bold;
        border-radius: 8px;
        padding: 10px 0;
        margin-top: 10px;
        margin-bottom: 5px;
        border: 1px solid #FFFFFF00;
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


def format_text_html(text):
    """Wraps the text in the styled div."""
    escaped_text = text.replace('\n', '<br>')
    return f'<div class="dyslexia-text">{escaped_text}</div>'


def generate_tts_audio(text, speed_level):
    """Generates and plays TTS audio using gTTS, controlled by speed_level (0=Slow, 1=Normal/Fast)."""
    if not text.strip():
        return None
    try:
        text_to_speak = text[:4000]
        is_slow = (speed_level == 0)
        
        tts = gTTS(text=text_to_speak, lang='en', slow=is_slow)
        mp3_fp = io.BytesIO()
        tts.write_to_fp(mp3_fp)
        mp3_fp.seek(0)
        return mp3_fp
    except Exception as e:
        st.error(f"TTS Error: Could not generate audio. ({e})")
        return None

# --- Profile Management Functions ---

PROFILES_FILE = "user_profiles.json"
def load_profiles():
    if os.path.exists(PROFILES_FILE):
        try:
            with open(PROFILES_FILE, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            return {}
    return {}

def save_profile(name, settings):
    profiles = load_profiles()
    profiles[name] = settings
    try:
        with open(PROFILES_FILE, 'w') as f:
            json.dump(profiles, f, indent=4)
        st.success(f"Settings saved as '{name}'.")
    except Exception as e:
        st.error(f"Failed to save profile: {e}")

# --- Initialize Session State ---
if 'current_text' not in st.session_state:
    st.session_state.current_text = ""
if 'settings' not in st.session_state:
    st.session_state.settings = DEFAULT_SETTINGS.copy()
if 'profile_list' not in st.session_state:
    st.session_state.profile_list = load_profiles()
if 'ocr_output' not in st.session_state:
    st.session_state.ocr_output = ""

# Apply initial custom styles 
apply_custom_styles(st.session_state.settings)


st.title("🧠 Dyslexia-Friendly Reader Tool")
st.markdown("---")

# --- Sidebar for Customization and Profiles (Settings Panel) ---
with st.sidebar:
    st.header("Reading Controls")

    # --- 1. Load Profile Section ---
    st.subheader("1. Load/Save Profile")
    profile_names = list(st.session_state.profile_list.keys())
    selected_profile = st.selectbox("Select Profile", ["--- New Session ---"] + profile_names)
    
    if selected_profile != "--- New Session ---" and st.button("Activate Profile", key="activate_profile"):
        st.session_state.settings = st.session_state.profile_list[selected_profile]
        st.rerun()
    
    with st.expander("Save Current Settings"):
        new_profile_name = st.text_input("Profile Name", key="new_profile_name")
        if st.button("Save Profile", key="save_profile"):
            if new_profile_name:
                save_profile(new_profile_name, st.session_state.settings.copy())
                st.session_state.profile_list = load_profiles()
                st.rerun()
            else:
                st.warning("Please enter a profile name.")

    st.markdown("---")
    
    # --- 2. Customization Controls Section ---
    st.subheader("2. Text Customization")
    
    st.session_state.settings['font'] = st.selectbox(
        "Font Selection", 
        options=FONTS, 
        index=FONTS.index(st.session_state.settings['font']),
        key='font_select'
    )
    st.session_state.settings['size'] = st.slider(
        "Font Size (px)", 
        min_value=12, max_value=48, 
        value=st.session_state.settings['size'],
        step=2,
        key='font_size_slider'
    )
    st.session_state.settings['lineh'] = st.slider(
        "Line Spacing (em)", 
        min_value=1.0, max_value=3.0, 
        value=st.session_state.settings['lineh'], 
        step=0.1,
        key='lineh_slider'
    )
    st.session_state.settings['wspace'] = st.slider(
        "Word Spacing (em)", 
        min_value=0.0, max_value=1.0, 
        value=st.session_state.settings['wspace'], 
        step=0.1,
        key='wspace_slider'
    )
    st.session_state.settings['colors'] = st.selectbox(
        "Color Scheme", 
        options=list(COLORS.keys()), 
        index=list(COLORS.keys()).index(st.session_state.settings['colors']),
        key='colors_select'
    )
    
    st.markdown("---")
    
    # --- 3. TTS Controls (With Speed) ---
    st.subheader("3. Text-to-Speech")
    
    tts_enable_toggle = st.toggle("Enable Audio Playback", key="tts_enable_toggle")
    
    speed_level = st.radio(
        "Playback Speed",
        options=["Slow", "Normal/Fast"],
        index=1,
        key="tts_speed_radio",
        horizontal=True
    )
    
    if st.session_state.current_text and tts_enable_toggle:
        st.caption("Generating audio...")
        
        speed_param = 0 if speed_level == "Slow" else 1
        audio_data = generate_tts_audio(st.session_state.current_text, speed_param)
        
        if audio_data:
            st.audio(audio_data, format='audio/mp3', start_time=0)
            
        st.caption("⚠️ **Limitation:** Real-time word highlighting is not possible in this web setup.")
    elif not st.session_state.current_text:
        st.info("Paste or upload text to enable TTS.")

    st.markdown("---")
    
    # --- 4. AI Tools Toggle ---
    st.subheader("4. AI Tools")
    summarize_toggle = st.toggle("Enable AI Summarization", key="summarize_toggle")


# --- Main Content Area (Input & Display) ---
col1, col2 = st.columns([1, 1.5])

with col1:
    st.header("Enter Text For Reading") 
    
    # --- EDITED INPUT LAYOUT: Using TABS to mimic segmented buttons ---
    tab_paste, tab_upload, tab_scan = st.tabs([
        "Paste Text", 
        "Upload File", 
        "Scan Text (OCR)"
    ])

    with tab_paste:
        input_text = st.text_area("Paste text here", height=300, key="paste_input")

    with tab_upload:
        uploaded_file = st.file_uploader(
            "Upload File (TXT, PDF, DOCX, PPTX)", 
            type=['txt', 'pdf', 'docx', 'pptx']
        )
        
    with tab_scan:
        uploaded_image = st.file_uploader("Upload an Image to Scan (.png, .jpg)", type=['png', 'jpg', 'jpeg'])
        if uploaded_image:
            if st.button("SCAN AND REVIEW", key="run_ocr_button"):
                with st.spinner("Processing image via Tesseract OCR..."):
                    try:
                        img = Image.open(uploaded_image)
                        extracted_text = pytesseract.image_to_string(img)
                        st.session_state.ocr_output = extracted_text
                        st.success("Text extracted. Review below.")
                        st.rerun()
                    except pytesseract.TesseractNotFoundError:
                        st.error("Tesseract program not found. Check installation/path.")
                    except Exception as e:
                        st.error(f"An error occurred during OCR: {e}")

    # --- MAIN SUBMISSION BUTTON (Mimics Video's CONVERT/READ button) ---
    if st.button("CONVERT/READ", key="convert_read_main"):
        text_to_process = ""
        
        # Priority for Text Processing: 1. OCR Review, 2. File Upload, 3. Paste Input
        if st.session_state.ocr_output:
             text_to_process = st.session_state.ocr_output
             st.session_state.ocr_output = "" # Clear after use
        elif uploaded_file is not None:
            text_to_process = extract_text_from_file(uploaded_file)
        elif input_text:
            text_to_process = input_text
        
        if text_to_process:
            st.session_state.current_text = text_to_process
            st.rerun()
        else:
            st.warning("Please paste text, upload a file, or scan an image before converting.")
        
    
    # --- OCR Review Area (Below the main button to force visibility) ---
    if st.session_state.ocr_output:
        st.markdown("---")
        st.subheader("OCR Review (Confirm Text)")
        reviewed_text = st.text_area("OCR Output (Editable)", value=st.session_state.ocr_output, height=200, key="ocr_review_area")
        
        if st.button("Use Reviewed Text", key="use_reviewed_text"):
            st.session_state.current_text = reviewed_text
            st.session_state.ocr_output = ""
            st.rerun()


with col2:
    st.header("Reformattéd Reading View")
    
    if not st.session_state.current_text:
        st.info("Paste, upload, or scan text in the left panel to begin reading.")
    else:
        # Display reformatted text
        st.markdown(format_text_html(st.session_state.current_text), unsafe_allow_html=True)
        
        # Display AI Summary (if toggled)
        if summarize_toggle:
            st.markdown("---")
            st.subheader("📚 AI-Generated Summary (Review for Context)")
            
            with st.spinner("Generating Summary..."):
                try:
                    summary_result = summarizer(
                        st.session_state.current_text, 
                        max_length=150, 
                        min_length=30, 
                        do_sample=False
                    )
                    summary_text = summary_result[0]['summary_text']
                    st.info(summary_text)

                except Exception as e:
                    st.error(f"AI Summarization failed. Error: {e}")