"""
ProofSAR AI - Enterprise AML Compliance Platform
Production-grade Glass-Box AML Copilot for Barclays Hackathon
"""

import streamlit as st
import pandas as pd
import sys
import os
from pathlib import Path
import logging
from datetime import datetime
import time

# Load .env before anything else
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

# Add backend to path
sys.path.append(str(Path(__file__).parent.parent / "backend"))

# Add current directory to path
sys.path.append(str(Path(__file__).parent))

# Import SystemController for centralized operations
try:
    from system_controller import SystemController
    SYSTEM_CONTROLLER_AVAILABLE = True
except ImportError:
    SYSTEM_CONTROLLER_AVAILABLE = False
    print("⚠️ SystemController not available - using fallback")

# Import secrets manager first
try:
    from config.secrets import get_secret, get_secrets_manager
except ImportError:
    # Fallback for development
    def get_secret(key: str, default=None):
        return default
    
    class MockSecretsManager:
        def get_config(self):
            class SimpleConfig:
                def get_streamlit_config(self):
                    return {
                        "page_title": "ProofSAR AI",
                        "page_icon": "🛡️",
                        "layout": "wide",
                        "initial_sidebar_state": "expanded"
                    }
                def get_alert_recipients(self):
                    return {"high_risk": ["compliance@barclays.com"]}
                @property
                def ai_model(self):
                    class AIModelConfig:
                        def __init__(self):
                            self.use_gemini = False
                    return AIModelConfig()
            return SimpleConfig()
    
    def get_secrets_manager():
        return MockSecretsManager()

# Import enterprise components
from components.dashboard import EnterpriseDashboard
from components.risk_metrics import RiskMetricsComponent
from components.upload_zone import EnterpriseUploadZone
from components.reasoning_panel import ReasoningPanel
from components.audit_view import AuditViewComponent

# Import utilities
from utils.session_manager import get_session_manager
from utils.error_handler import get_error_handler, enterprise_error_handler, show_error_boundary

# Import data loader for CSV dataset cases
# NOTE: Uses importlib to avoid namespace collision with frontend/utils/
try:
    import importlib.util as _ilu
    _data_loader_path = str(Path(__file__).parent.parent / "utils" / "data_loader.py")
    _spec = _ilu.spec_from_file_location("data_loader", _data_loader_path)
    _data_loader_mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_data_loader_mod)

    load_sar_dataset = _data_loader_mod.load_dataset
    get_dataset_case = _data_loader_mod.get_case
    get_case_summary = _data_loader_mod.get_case_summary
    case_to_customer_profile = _data_loader_mod.case_to_customer_profile
    case_to_detection_context = _data_loader_mod.case_to_detection_context
    DATASET_AVAILABLE = True
except Exception as _dl_err:
    DATASET_AVAILABLE = False
    logging.warning(f"Dataset loader not available: {_dl_err}")

# Initialize config using secrets manager
try:
    secrets_manager = get_secrets_manager()
    config = secrets_manager.get_config()
except Exception:
    # Ultimate fallback
    class SimpleConfig:
        def get_streamlit_config(self):
            return {
                "page_title": "ProofSAR AI",
                "page_icon": "🛡️",
                "layout": "wide",
                "initial_sidebar_state": "expanded"
            }
        
        def get_alert_recipients(self):
            return {"high_risk": ["compliance@barclays.com"]}
        
        @property
        def ai_model(self):
            class AIModelConfig:
                def __init__(self):
                    self.use_gemini = False
            return AIModelConfig()
    
    config = SimpleConfig()

# Import backend services
from detection.structuring import ComprehensiveDetectionEngine
from reasoning.guilt_engine import GuiltReasoningEngine
from ai_engine.gemini_client import AIGenerator
from audit.hash_chain import AuditLogger
from alerts.gmail_service import GmailAlertService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ProofSARApp:
    """Main ProofSAR AI application class"""
    
    def __init__(self):
        # Initialize config using secrets manager
        try:
            secrets_manager = get_secrets_manager()
            self.config = secrets_manager.get_config()
        except Exception:
            # Ultimate fallback
            class SimpleConfig:
                def get_streamlit_config(self):
                    return {
                        "page_title": "ProofSAR AI",
                        "page_icon": "🛡️",
                        "layout": "wide",
                        "initial_sidebar_state": "expanded"
                    }
                
                def get_alert_recipients(self):
                    return {"high_risk": ["compliance@barclays.com"]}
                
                @property
                def ai_model(self):
                    class AIModelConfig:
                        def __init__(self):
                            self.use_gemini = False
                    return AIModelConfig()
            
            self.config = SimpleConfig()
        
        # Ensure config has required methods
        if not hasattr(self.config, 'get_streamlit_config'):
            def get_streamlit_config(self):
                return {
                    "page_title": "ProofSAR AI",
                    "page_icon": "🛡️", 
                    "layout": "wide",
                    "initial_sidebar_state": "expanded"
                }
            # Bind method to config object
            import types
            self.config.get_streamlit_config = types.MethodType(get_streamlit_config, self.config)
        
        if not hasattr(self.config, 'get_alert_recipients'):
            def get_alert_recipients(self):
                return {"high_risk": ["compliance@barclays.com"]}
            # Bind method to config object
            self.config.get_alert_recipients = types.MethodType(get_alert_recipients, self.config)
        
        self.session_manager = get_session_manager()
        self.error_handler = get_error_handler()
        
        # Initialize components
        self.dashboard = EnterpriseDashboard()
        self.risk_metrics = RiskMetricsComponent()
        self.upload_zone = EnterpriseUploadZone()
        self.reasoning_panel = ReasoningPanel()
        self.audit_view = AuditViewComponent()
        
        # Initialize backend services
        self.detection_engine = ComprehensiveDetectionEngine()
        self.reasoning_engine = GuiltReasoningEngine()
        
        # Get AI model configuration safely
        ai_model_config = getattr(self.config, 'ai_model', None)
        if ai_model_config:
            use_gemini = getattr(ai_model_config, 'use_gemini', False)
        else:
            use_gemini = False
            
        self.ai_generator = AIGenerator(use_gemini=use_gemini)
        self.audit_logger = AuditLogger()
        self.alert_service = GmailAlertService()
        
        # Initialize SystemController with session state management
        self._init_system_controller()
        
        logger.info("ProofSAR AI application initialized")
    
    def _init_system_controller(self):
        """Initialize SystemController with session state management"""
        if SYSTEM_CONTROLLER_AVAILABLE:
            # Use session state to prevent multiple instances
            if "system_controller" not in st.session_state:
                st.session_state.system_controller = SystemController()
                logger.info("🧠 SystemController initialized in session state")
            else:
                logger.info("🔄 Using existing SystemController from session state")
        else:
            st.session_state.system_controller = None
            logger.warning("⚠️ SystemController not available")
    
    def get_system_controller(self):
        """Get SystemController from session state"""
        return st.session_state.get("system_controller")
    
    def configure_page(self) -> None:
        """Configure Streamlit page settings"""
        st.set_page_config(**self.config.get_streamlit_config())
    
    def apply_enterprise_styling(self) -> None:
        """Apply enterprise-grade CSS styling"""
        st.markdown("""
        <style>
            /* Import Google Fonts */
            @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
            
            /* Global Styles */
            * {
                font-family: 'Inter', sans-serif;
            }
            
            /* Hide Streamlit branding */
            #MainMenu {visibility: hidden;}
            footer {visibility: hidden;}
            
            /* Main container */
            .main {
                background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
            }
            
            /* Animated header */
            .main-header {
                font-size: 3rem;
                font-weight: 700;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
                margin-bottom: 0.5rem;
                animation: fadeInDown 0.8s ease-out;
            }
            
            @keyframes fadeInDown {
                from {
                    opacity: 0;
                    transform: translateY(-20px);
                }
                to {
                    opacity: 1;
                    transform: translateY(0);
                }
            }
            
            .sub-header {
                font-size: 1.2rem;
                color: #6c757d;
                margin-bottom: 2rem;
                animation: fadeIn 1s ease-out;
            }
            
            @keyframes fadeIn {
                from { opacity: 0; }
                to { opacity: 1; }
            }
            
            /* Enhanced metric cards */
            .metric-card {
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                padding: 2rem;
                border-radius: 15px;
                color: white;
                box-shadow: 0 10px 30px rgba(0,0,0,0.2);
                transition: transform 0.3s ease, box-shadow 0.3s ease;
                animation: slideInUp 0.6s ease-out;
                position: relative;
                overflow: hidden;
            }
            
            .metric-card::before {
                content: '';
                position: absolute;
                top: 0;
                left: -100%;
                width: 100%;
                height: 100%;
                background: linear-gradient(90deg, transparent, rgba(255,255,255,0.2), transparent);
                transition: left 0.5s;
            }
            
            .metric-card:hover::before {
                left: 100%;
            }
            
            .metric-card:hover {
                transform: translateY(-5px);
                box-shadow: 0 15px 40px rgba(0,0,0,0.3);
            }
            
            @keyframes slideInUp {
                from {
                    opacity: 0;
                    transform: translateY(30px);
                }
                to {
                    opacity: 1;
                    transform: translateY(0);
                }
            }
            
            /* Card container */
            .card {
                background: white;
                padding: 2rem;
                border-radius: 15px;
                box-shadow: 0 5px 20px rgba(0,0,0,0.1);
                margin: 1rem 0;
                transition: all 0.3s ease;
            }
            
            .card:hover {
                box-shadow: 0 8px 30px rgba(0,0,0,0.15);
                transform: translateY(-3px);
            }
            
            /* Info box */
            .info-box {
                background: white;
                padding: 1.5rem;
                border-left: 5px solid #00A9E0;
                border-radius: 10px;
                margin: 1rem 0;
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
                transition: all 0.3s ease;
            }
            
            .info-box:hover {
                box-shadow: 0 8px 25px rgba(0,0,0,0.15);
                transform: translateX(5px);
            }
            
            /* Risk meter */
            .risk-meter {
                width: 100%;
                height: 30px;
                background: linear-gradient(90deg, #28a745 0%, #ffc107 50%, #dc3545 100%);
                border-radius: 15px;
                position: relative;
                overflow: hidden;
            }
            
            .risk-indicator {
                position: absolute;
                width: 4px;
                height: 40px;
                background: white;
                box-shadow: 0 0 10px rgba(0,0,0,0.5);
                top: -5px;
                transition: left 0.5s ease;
            }
            
            /* Enhanced buttons */
            .stButton>button {
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                font-weight: 600;
                border-radius: 10px;
                padding: 0.75rem 2rem;
                border: none;
                transition: all 0.3s ease;
                box-shadow: 0 4px 15px rgba(102, 126, 234, 0.4);
            }
            
            .stButton>button:hover {
                transform: translateY(-2px);
                box-shadow: 0 6px 20px rgba(102, 126, 234, 0.6);
            }
            
            /* Progress bar */
            .stProgress > div > div > div > div {
                background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
            }
            
            /* Sidebar enhancement */
            [data-testid="stSidebar"] {
                background: linear-gradient(180deg, #2c3e50 0%, #34495e 100%);
            }
            
            [data-testid="stSidebar"] .stRadio > label {
                color: white;
                font-weight: 600;
            }
            
            [data-testid="stSidebar"] .stMarkdown {
                color: white;
            }
            
            /* Data table enhancement */
            .dataframe {
                border-radius: 10px;
                overflow: hidden;
                box-shadow: 0 5px 15px rgba(0,0,0,0.1);
            }
            
            /* Loading overlay */
            .loading-overlay {
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                background: rgba(255,255,255,0.9);
                display: flex;
                justify-content: center;
                align-items: center;
                z-index: 9999;
            }
            
            .loading-spinner {
                width: 50px;
                height: 50px;
                border: 5px solid #f3f3f3;
                border-top: 5px solid #667eea;
                border-radius: 50%;
                animation: spin 1s linear infinite;
            }
            
            @keyframes spin {
                0% { transform: rotate(0deg); }
                100% { transform: rotate(360deg); }
            }
        </style>
        """, unsafe_allow_html=True)
    
    def render_header(self) -> None:
        """Render application header"""
        col1, col2 = st.columns([4, 1])
        with col1:
            st.markdown('<p class="main-header">🛡️ ProofSAR AI</p>', unsafe_allow_html=True)
            st.markdown('<p class="sub-header">Glass-Box AML Compliance Copilot | Enterprise-Grade SAR Generation</p>', unsafe_allow_html=True)
        with col2:
            st.image("https://via.placeholder.com/200x60/00A9E0/FFFFFF?text=BARCLAYS", width=200)
    
    def render_sidebar(self) -> None:
        """Render enterprise sidebar"""
        with st.sidebar:
            st.markdown("### 🎛️ Control Panel")
            
            # AI Model Toggle
            st.markdown("#### 🤖 AI Engine")
            current_model = "Gemini Pro 1.5" if self.ai_generator.use_gemini else "Llama 2 7B (Local)"
            
            col_a, col_b = st.columns(2)
            with col_a:
                if st.button("☁️ Gemini", use_container_width=True, key="gemini_btn"):
                    try:
                        # Health check for Gemini service
                        import requests
                        import time
                        from streamlit.components.v1 import html as st_html
                        
                        # Show toast notification
                        st.toast("🔄 Checking Gemini service...", icon="⏳")
                        
                        # Health check with timeout
                        health_response = requests.get("http://localhost:3000/health", timeout=3)
                        
                        if health_response.status_code == 200:
                            # Log model toggle in audit
                            try:
                                self.audit_logger.log_action(
                                    action="AI_MODEL_SWITCH",
                                    user=self.session_manager.get_session_info().get("user_id", "system"),
                                    case_id="SYSTEM",
                                    details={"previous_model": "Llama 2 7B", "new_model": "Gemini Pro 1.5"},
                                )
                            except Exception as audit_error:
                                # Continue even if audit fails
                                pass
                            
                            # Update model state
                            self.ai_generator.use_gemini = True
                            self.session_manager.add_notification("Switched to Gemini Pro 1.5", "success")
                            self.session_manager.update_activity()
                            
                            # Safe redirect using components.html
                            redirect_js = """
                            <script>
                                window.open('http://localhost:3000', '_blank');
                            </script>
                            """
                            st_html(redirect_js, height=0)
                            
                            st.success("✅ Gemini service is online - Opening new tab...")
                            time.sleep(1)
                            st.rerun()
                        else:
                            st.error("🚫 Gemini service returned error status")
                            
                    except requests.exceptions.RequestException:
                        st.error("🚫 Gemini service is offline at http://localhost:3000")
                        st.info("💡 Please ensure Gemini UI server is running on port 3000")
                    except Exception as e:
                        st.error(f"❌ Failed to connect to Gemini: {str(e)}")
            
            with col_b:
                if st.button("💻 Local", use_container_width=True, key="local_btn"):
                    try:
                        # Log model toggle in audit
                        self.audit_logger.log_action(
                            action="AI_MODEL_SWITCH",
                            user=self.session_manager.get_session_info().get("user_id", "system"),
                            case_id="SYSTEM",
                            details={"previous_model": "Gemini Pro 1.5", "new_model": "Llama 2 7B"},
                        )
                    except Exception:
                        # Continue even if audit fails
                        pass
                    
                    self.ai_generator.use_gemini = False
                    self.session_manager.add_notification("Switched to Local LLM", "info")
                    self.session_manager.update_activity()
                    st.rerun()
            
            if self.ai_generator.use_gemini:
                st.success("✅ Using: **Gemini Pro 1.5** (Cloud)")
            else:
                st.info("✅ Using: **Llama 2 7B** (Local)")
            
            st.markdown("---")
            
            # Session Info
            st.markdown("#### 👤 Session Info")
            session_info = self.session_manager.get_session_info()
            st.caption(f"User: {session_info['user_id']}")
            st.caption(f"Role: {session_info['user_role']}")
            st.caption(f"Duration: {session_info['session_duration']}")
            
            st.markdown("---")
            
            # Navigation
            st.markdown("#### 🧭 Navigation")
            pages = {
                "🏠 Dashboard": "dashboard",
                "📊 Case Analysis": "analysis",
                "✍️ SAR Generator": "generator",
                "🔐 Audit Trail": "audit",
                "📧 Alerts": "alerts",
                "📈 Analytics": "analytics"
            }
            
            selected_page = st.radio(
                "Go to:",
                list(pages.keys()),
                index=list(pages.keys()).index(self.session_manager.get_session_info()['current_page']) if self.session_manager.get_session_info()['current_page'] in pages else 0,
                label_visibility="collapsed"
            )
            
            if selected_page != self.session_manager.get_session_info()['current_page']:
                self.session_manager.set_page(selected_page)
                st.rerun()
            
            st.markdown("---")
            
            # System Status
            st.markdown("#### ℹ️ System Status")
            st.caption(f"🕐 {datetime.now().strftime('%H:%M:%S')}")
            st.caption("🌐 Version: 2.0.0")
            st.caption("🔒 Secure Mode: ON")
            
            # Notifications
            notifications = self.session_manager.get_notifications(unread_only=True)
            if notifications:
                st.markdown(f"#### 🔔 Notifications ({len(notifications)})")
                for notification in notifications[:3]:
                    st.caption(f"• {notification['message']}")
    
    def render_dashboard_page(self) -> None:
        """Render dashboard page"""
        st.markdown("## 📈 Executive Dashboard")
        
        # Sample metrics data
        metrics_data = {
            "total_cases": 12,
            "high_risk": 5,
            "sars_filed": 8,
            "accuracy": 94
        }
        
        # Render KPI metrics
        self.dashboard.render_kpi_metrics(metrics_data)
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        # Charts section
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.markdown("### 📊 Risk Distribution")
            self.dashboard.render_risk_distribution()
            st.markdown('</div>', unsafe_allow_html=True)
        
        with col2:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.markdown("### 📈 Detection Trends")
            self.dashboard.render_detection_trends()
            st.markdown('</div>', unsafe_allow_html=True)
        
        # Recent cases
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 🔍 Recent High-Risk Cases")
        self.dashboard.render_recent_cases()
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Activity heatmap
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 🗺️ Activity Heat Map (Last 7 Days)")
        self.dashboard.render_activity_heatmap()
        st.markdown('</div>', unsafe_allow_html=True)
    
    def render_analysis_page(self) -> None:
        """Render case analysis page"""
        st.markdown("## 📊 Advanced Case Analysis")
        
        # ── Dataset Case Selector (additive — no UI layout change) ──
        if DATASET_AVAILABLE:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.markdown("### 📂 Load Case from Dataset")
            try:
                summaries = get_case_summary()
                if summaries:
                    options = ["— Select a case —"] + [
                        f"{s['case_id']} | {s.get('customer_name','N/A')} | {s.get('alert_type','N/A')} | Risk: {s.get('risk_rating','N/A')}"
                        for s in summaries
                    ]
                    selected = st.selectbox(
                        "Choose a pre-loaded AML case:",
                        options,
                        index=0,
                        key="dataset_case_selector",
                    )
                    if selected != "— Select a case —":
                        chosen_case_id = selected.split("|")[0].strip()
                        if st.button("🚀 Load & Analyze Case", type="primary", key="load_dataset_case_btn"):
                            self._run_dataset_case_analysis(chosen_case_id)
                else:
                    st.info("No cases found in dataset.")
            except Exception as e:
                st.warning(f"Could not load dataset: {e}")
            st.markdown('</div>', unsafe_allow_html=True)
            st.markdown("---")
        
        # File upload section
        st.markdown('<div class="card">', unsafe_allow_html=True)
        uploaded_df = self.upload_zone.render_upload_interface()
        st.markdown('</div>', unsafe_allow_html=True)
        
        if uploaded_df is not None:
            # Data overview
            self.upload_zone.render_data_overview(uploaded_df)
            
            # Data filters
            filtered_df = self.upload_zone.render_data_filters(uploaded_df)
            
            # Show filtered data
            st.markdown("#### 📋 Filtered Transactions")
            st.dataframe(filtered_df, use_container_width=True, height=300)
            
            # Run analysis button
            if st.button("🔍 Run Detection Analysis", type="primary", use_container_width=True):
                self._run_detection_analysis(uploaded_df)
        
        # Show results if available
        case_data = self.session_manager.get_case_data()
        if case_data['detection_results']:
            self._render_detection_results(case_data['detection_results'])
    
    def render_generator_page(self) -> None:
        """Render SAR generator page with full workflow"""
        st.markdown("## ✍️ SAR Generator")
        
        case_data = self.session_manager.get_case_data()
        
        if not case_data['case_id']:
            st.info("Please complete case analysis first to generate SAR.")
            return
        
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown(f"### 📋 Case: {case_data['case_id']}")
        
        # Reasoning panel
        if case_data['reasoning_results']:
            self.reasoning_panel.render_reasoning_summary(case_data['reasoning_results'])
        
        st.markdown('</div>', unsafe_allow_html=True)
        
        # ── Generate SAR button ──
        if st.button("📝 Generate SAR Report", type="primary", use_container_width=True):
            self._generate_sar_report()
        
        # ── Display / Edit SAR ──
        sar_text = st.session_state.get("sar_text", "")
        if sar_text:
            st.markdown("---")
            st.markdown("### 📄 Generated SAR Narrative")
            
            old_text = sar_text
            edited_sar = st.text_area(
                "Edit SAR text below (changes are tracked):",
                value=sar_text,
                height=400,
                key="sar_editor",
            )
            
            # Persist edits
            if edited_sar != old_text:
                st.session_state["sar_text"] = edited_sar
                # Log edit in audit
                try:
                    user_id = self.session_manager.get_session_info()["user_id"]
                    self.audit_logger.log_sar_edited(
                        user=user_id,
                        case_id=case_data["case_id"],
                        old_content=old_text,
                        new_content=edited_sar,
                        reason="Analyst manual edit",
                    )
                except Exception:
                    pass
                self.session_manager.add_notification("SAR text edited", "info")
            
            st.markdown("---")
            
            # ── PDF Download ──
            col_pdf, col_email = st.columns(2)
            
            with col_pdf:
                st.markdown("#### 📥 Download SAR as PDF")
                try:
                    pdf_bytes = self._generate_sar_pdf(case_data["case_id"], st.session_state["sar_text"])
                    st.download_button(
                        label="⬇️ Download PDF",
                        data=pdf_bytes,
                        file_name=f"SAR_{case_data['case_id']}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key="download_sar_pdf",
                    )
                    # Audit
                    try:
                        self.audit_logger.log_action(
                            action="PDF_DOWNLOADED",
                            user=self.session_manager.get_session_info()["user_id"],
                            case_id=case_data["case_id"],
                            details={"file": f"SAR_{case_data['case_id']}.pdf"},
                        )
                    except Exception:
                        pass
                except Exception as e:
                    st.error(f"PDF generation failed: {e}")
            
            with col_email:
                st.markdown("#### 📧 Email SAR Report")
                recipient = st.text_input(
                    "Recipient email",
                    value=os.getenv("ALERT_RECIPIENTS_HIGH_RISK", ""),
                    key="sar_email_recipient",
                )
                if st.button("📧 Send Email", use_container_width=True, key="send_sar_email_btn"):
                    if recipient:
                        self._send_sar_email(case_data["case_id"], st.session_state["sar_text"], recipient)
                    else:
                        st.warning("Please provide a recipient email address.")

    def render_audit_page(self) -> None:
        """Render audit trail page"""
        st.markdown("## 🔐 Audit Trail")
        
        # Render audit dashboard
        self.audit_view.render_audit_dashboard()
    
    def render_alerts_page(self) -> None:
        """Render alerts page"""
        st.markdown("## 📧 Alert Management")
        
        # Get alert statistics
        alert_stats = self.alert_service.get_alert_stats()
        
        # Alert statistics
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("📧 Total Sent", alert_stats['total_sent'])
        with col2:
            st.metric("❌ Failed", alert_stats['total_failed'])
        with col3:
            st.metric("📊 Success Rate", f"{alert_stats['success_rate']:.1%}")
        with col4:
            last_sent = alert_stats['last_sent']
            st.metric("🕐 Last Sent", last_sent[:10] if last_sent else "Never")
        
        # Alert history
        st.markdown("### 📋 Alert History")
        alert_history = self.alert_service.get_alert_history()
        
        if alert_history:
            alert_df = pd.DataFrame(alert_history)
            st.dataframe(alert_df, use_container_width=True)
        else:
            st.info("No alerts sent yet.")
    
    def render_analytics_page(self) -> None:
        """Render analytics page"""
        st.markdown("## 📈 Advanced Analytics")
        
        # Performance gauges
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 🎯 Performance Metrics")
        self.dashboard.render_performance_gauges()
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Monthly trends
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 📅 Monthly Case Volume")
        self.dashboard.render_monthly_trends()
        st.markdown('</div>', unsafe_allow_html=True)
        
        # ML performance
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 🤖 ML Model Performance")
        self.dashboard.render_ml_performance()
        st.markdown('</div>', unsafe_allow_html=True)
    
    @enterprise_error_handler("run_detection_analysis", show_user_error=True)
    def _run_detection_analysis(self, df: pd.DataFrame) -> None:
        """Run detection analysis on uploaded data"""
        with st.spinner("🔬 Running detection analysis..."):
            # Progress tracking
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            status_text.text("📊 Analyzing transaction patterns...")
            progress_bar.progress(25)
            
            # Run detection
            detection_results = self.detection_engine.analyze_all(df)
            self.session_manager.set_case_data(
                case_id=f"SAR-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                detection_results=detection_results
            )
            
            status_text.text("🧠 Generating reasoning...")
            progress_bar.progress(50)
            
            # Generate case ID and customer profile
            case_id = self.session_manager.get_case_data()['case_id']
            customer_profile = self._get_sample_customer_profile()
            
            status_text.text("⚖️ Applying legal framework...")
            progress_bar.progress(75)
            
            # Run reasoning
            reasoning_results = self.reasoning_engine.generate_reasoning(
                detection_results, customer_profile
            )
            
            self.session_manager.set_case_data(
                case_id=case_id,
                detection_results=detection_results,
                reasoning_results=reasoning_results
            )
            
            status_text.text("📝 Logging audit trail...")
            progress_bar.progress(90)
            
            # Log audit
            self.audit_logger.log_case_created(
                self.session_manager.get_session_info()['user_id'],
                case_id,
                {"transaction_count": len(df), "customer_id": "CUST-789012", "risk_level": detection_results['overall_risk']}
            )
            
            self.audit_logger.log_analysis_run(
                self.session_manager.get_session_info()['user_id'],
                case_id,
                detection_results
            )
            
            # Send alert if high risk
            if detection_results['risk_score'] >= 0.75:
                status_text.text("📧 Sending high-risk alerts...")
                alert = self.alert_service.send_high_risk_alert(
                    case_id,
                    detection_results['risk_score'],
                    self.config.get_alert_recipients()['high_risk']
                )
                self.session_manager.add_notification(f"High-risk alert sent for case {case_id}", "warning")
            
            progress_bar.progress(100)
            status_text.text("✅ Analysis complete!")
            
            time.sleep(1)
            st.success(f"✅ Analysis Complete! Case ID: **{case_id}**")
            self.session_manager.add_notification(f"Analysis completed for case {case_id}", "success")
    
    def _render_detection_results(self, detection_results: dict) -> None:
        """Render detection results"""
        st.markdown("---")
        st.markdown("## 🎯 Detection Results")
        
        # Risk assessment cards
        self.risk_metrics.render_risk_assessment_cards(detection_results)
        
        # Pattern breakdown
        st.markdown('<div class="card">', unsafe_allow_html=True)
        self.risk_metrics.render_pattern_breakdown(detection_results.get('all_patterns', []))
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Evidence viewer
        st.markdown('<div class="card">', unsafe_allow_html=True)
        self.risk_metrics.render_evidence_viewer(detection_results.get('all_evidence', []))
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Red flags
        if detection_results.get('all_red_flags'):
            st.markdown('<div class="card">', unsafe_allow_html=True)
            self.risk_metrics.render_red_flags(detection_results.get('all_red_flags', []))
            st.markdown('</div>', unsafe_allow_html=True)
        
        # SHAP explanation
        st.markdown('<div class="card">', unsafe_allow_html=True)
        self.risk_metrics.render_shap_explanation()
        st.markdown('</div>', unsafe_allow_html=True)
    
    def _generate_sar_report(self) -> None:
        """Generate SAR report using AI generator and store in session"""
        with st.spinner("📝 Generating SAR report..."):
            case_data = self.session_manager.get_case_data()
            case_id = case_data['case_id']
            detection_results = case_data.get('detection_results') or {}
            reasoning_results = case_data.get('reasoning_results') or {}
            customer_profile = self._get_sample_customer_profile()

            try:
                narrative = self.ai_generator.generate_sar_narrative(
                    detection_results=detection_results,
                    reasoning=reasoning_results,
                    customer_profile=customer_profile,
                    case_id=case_id,
                )
                sar_text = narrative.get("full_narrative", "")
            except Exception as gen_err:
                logger.warning(f"AI SAR generation failed, using fallback: {gen_err}")
                sar_text = self._fallback_sar_template(case_id, detection_results, customer_profile)

            if not sar_text:
                sar_text = self._fallback_sar_template(case_id, detection_results, customer_profile)

            # Store in session
            st.session_state["sar_text"] = sar_text
            st.session_state.sar_status = "Generated"

            # Audit
            try:
                user_id = self.session_manager.get_session_info()["user_id"]
                self.audit_logger.log_sar_generated(
                    user=user_id,
                    case_id=case_id,
                    sar_content=sar_text,
                    ai_model=self.ai_generator.model_name,
                )
            except Exception:
                pass

            self.session_manager.add_notification("SAR report generated successfully", "success")
            st.success("✅ SAR report generated successfully!")

    # ── Fallback SAR template ──
    @staticmethod
    def _fallback_sar_template(case_id: str, detection_results: dict, customer_profile: dict) -> str:
        """Produce a minimal SAR template when AI is unavailable."""
        risk = detection_results.get("overall_risk", "UNKNOWN")
        score = detection_results.get("risk_score", 0)
        patterns = detection_results.get("all_patterns", [])
        name = customer_profile.get("customer_name", "N/A")
        return (
            f"SUSPICIOUS ACTIVITY REPORT\n{'=' * 60}\n\n"
            f"Case ID: {case_id}\n"
            f"Customer: {name}\n"
            f"Risk Level: {risk} ({score:.0%})\n\n"
            f"Patterns Detected:\n" + "\n".join(f"  • {p}" for p in patterns) + "\n\n"
            f"This report requires analyst review.\n"
        )

    # ── PDF generation (ReportLab) ──
    def _generate_sar_pdf(self, case_id: str, sar_text: str) -> bytes:
        """Generate a proper PDF from SAR text using ReportLab."""
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.units import cm
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.enums import TA_LEFT
            import io

            buf = io.BytesIO()
            doc = SimpleDocTemplate(buf, pagesize=A4,
                                    leftMargin=2*cm, rightMargin=2*cm,
                                    topMargin=2*cm, bottomMargin=2*cm)
            styles = getSampleStyleSheet()
            title_style = ParagraphStyle("SARTitle", parent=styles["Title"], fontSize=16, spaceAfter=12)
            body_style = ParagraphStyle("SARBody", parent=styles["Normal"], fontSize=10, leading=14)

            story = []
            story.append(Paragraph(f"SAR Report — {case_id}", title_style))
            story.append(Spacer(1, 0.5*cm))

            for line in sar_text.split("\n"):
                # Escape XML entities for ReportLab
                safe_line = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                if safe_line.strip():
                    story.append(Paragraph(safe_line, body_style))
                else:
                    story.append(Spacer(1, 0.3*cm))

            doc.build(story)
            pdf_bytes = buf.getvalue()
            buf.close()

            # Also save to reports/ directory
            reports_dir = Path(__file__).parent.parent / "reports"
            reports_dir.mkdir(exist_ok=True)
            pdf_path = reports_dir / f"SAR_{case_id}.pdf"
            with open(pdf_path, "wb") as f:
                f.write(pdf_bytes)

            return pdf_bytes
        except ImportError:
            # Fallback: plain-text "PDF"
            return sar_text.encode("utf-8")

    # ── Email sending (Gmail SMTP SSL) ──
    def _send_sar_email(self, case_id: str, sar_text: str, recipient: str) -> None:
        """Send SAR report via Gmail SMTP with PDF attachment."""
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText
        from email.mime.application import MIMEApplication

        smtp_email = os.getenv("EMAIL_USERNAME", "")
        smtp_password = os.getenv("EMAIL_PASSWORD", "")
        smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "465"))

        if not smtp_email or not smtp_password:
            st.warning("⚠️ Email credentials not configured in .env (EMAIL_USERNAME / EMAIL_PASSWORD).")
            return

        try:
            pdf_bytes = self._generate_sar_pdf(case_id, sar_text)

            msg = MIMEMultipart()
            msg["From"] = smtp_email
            msg["To"] = recipient
            msg["Subject"] = f"🛡️ ProofSAR AI — SAR Report {case_id}"

            body = (
                f"Please find attached the Suspicious Activity Report for case {case_id}.\n\n"
                "This is an automated message from ProofSAR AI."
            )
            msg.attach(MIMEText(body, "plain"))

            attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
            attachment.add_header("Content-Disposition", "attachment", filename=f"SAR_{case_id}.pdf")
            msg.attach(attachment)

            # Try SSL first, fall back to TLS
            try:
                with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=15) as server:
                    server.login(smtp_email, smtp_password)
                    server.send_message(msg)
            except Exception:
                with smtplib.SMTP(smtp_server, 587, timeout=15) as server:
                    server.starttls()
                    server.login(smtp_email, smtp_password)
                    server.send_message(msg)

            # Audit
            try:
                self.audit_logger.log_alert_sent(
                    user=self.session_manager.get_session_info()["user_id"],
                    case_id=case_id,
                    recipients=[recipient],
                    alert_type="SAR_EMAIL",
                    email_status={"status": "sent"},
                )
            except Exception:
                pass

            self.session_manager.add_notification(f"SAR emailed to {recipient}", "success")
            st.success(f"✅ Email sent to {recipient}")
        except Exception as e:
            logger.error(f"Email send failed: {e}")
            st.error(f"❌ Email failed: {e}")
    
    def _get_sample_customer_profile(self) -> dict:
        """Get sample customer profile — prefers dataset case if loaded"""
        dataset_case = st.session_state.get("dataset_case_data")
        if dataset_case and DATASET_AVAILABLE:
            return case_to_customer_profile(dataset_case)
        return {
            'customer_name': 'Rajesh Kumar',
            'account_number': 'ACC-1001',
            'customer_id': 'CUST-789012',
            'pan': 'ABCDE1234F',
            'account_type': 'Savings',
            'account_opening_date': '2020-01-15',
            'occupation': 'Business Owner',
            'annual_income': 2000000,
            'income_source': 'Business Profits',
            'address': '123 MG Road, Mumbai 400001',
            'phone': '+91-9876543210',
            'kyc_status': 'Verified',
            'risk_category': 'Medium',
            'reporting_bank': 'Barclays Bank India'
        }
    
    @enterprise_error_handler("run_dataset_case_analysis", show_user_error=True)
    def _run_dataset_case_analysis(self, case_id: str) -> None:
        """Run full analysis pipeline using a case loaded from the CSV dataset."""
        if not DATASET_AVAILABLE:
            st.error("Dataset loader is unavailable.")
            return

        with st.spinner(f"🔬 Analyzing dataset case {case_id}..."):
            progress_bar = st.progress(0)
            status_text = st.empty()

            # Step 1 — Load case from CSV
            status_text.text("📂 Loading case from dataset...")
            progress_bar.progress(10)
            case_data = get_dataset_case(case_id)
            if not case_data:
                st.error(f"Case {case_id} not found in dataset.")
                return

            # Step 2 — Populate session
            status_text.text("📋 Populating session data...")
            progress_bar.progress(20)
            self.session_manager.set_case_from_dataset(case_data)

            # Step 3 — Build detection context from case metadata
            status_text.text("📊 Building detection context...")
            progress_bar.progress(35)
            detection_results = case_to_detection_context(case_data)

            self.session_manager.set_case_data(
                case_id=case_id,
                detection_results=detection_results,
            )

            # Step 4 — Build customer profile & run reasoning
            status_text.text("🧠 Generating reasoning...")
            progress_bar.progress(50)
            customer_profile = case_to_customer_profile(case_data)
            reasoning_results = self.reasoning_engine.generate_reasoning(
                detection_results, customer_profile
            )

            self.session_manager.set_case_data(
                case_id=case_id,
                detection_results=detection_results,
                reasoning_results=reasoning_results,
            )

            # Step 5 — Audit logging
            status_text.text("📝 Logging audit trail...")
            progress_bar.progress(70)
            user_id = self.session_manager.get_session_info()["user_id"]

            self.audit_logger.log_case_created(
                user_id,
                case_id,
                {
                    "transaction_count": int(case_data.get("total_transactions", 0)),
                    "customer_id": case_data.get("customer_id", "N/A"),
                    "risk_level": detection_results["overall_risk"],
                },
            )
            self.audit_logger.log_analysis_run(user_id, case_id, detection_results)

            # Step 6 — Alert if high risk
            if detection_results["risk_score"] >= 0.75:
                status_text.text("📧 Sending high-risk alerts...")
                progress_bar.progress(85)
                alert = self.alert_service.send_high_risk_alert(
                    case_id,
                    detection_results["risk_score"],
                    self.config.get_alert_recipients()["high_risk"],
                )
                self.session_manager.add_notification(
                    f"High-risk alert sent for case {case_id}", "warning"
                )

            progress_bar.progress(100)
            status_text.text("✅ Dataset case analysis complete!")
            time.sleep(1)
            st.success(
                f"✅ Analysis Complete! Case **{case_id}** — "
                f"Risk: **{detection_results['overall_risk']}** "
                f"({detection_results['risk_score']:.0%})"
            )
            self.session_manager.add_notification(
                f"Dataset case {case_id} analyzed successfully", "success"
            )
    
    def render_footer(self) -> None:
        """Render application footer"""
        st.markdown("---")
        st.markdown("""
        <div style="text-align: center; color: #6c757d; padding: 2rem; background: white; border-radius: 15px; box-shadow: 0 5px 15px rgba(0,0,0,0.1);">
            <strong style="font-size: 1.2rem; color: #667eea;">ProofSAR AI v2.0</strong><br>
            <span style="font-size: 1rem;">Glass-Box AML Compliance Platform</span><br><br>
            <span style="font-size: 0.9rem;">Built with ❤️ for Barclays Hackathon 2024 | Powered by Advanced AI & Cryptographic Audit</span><br>
            <span style="font-size: 0.8rem; opacity: 0.7;">🛡️ Secure • 🔍 Transparent • ⚡ Fast</span>
        </div>
        """, unsafe_allow_html=True)
    
    def render_system_controller_page(self) -> None:
        """Render System Controller page with audit integrity verification"""
        st.markdown('<div class="main-content">', unsafe_allow_html=True)
        
        st.markdown("## 🧠 System Controller")
        st.markdown("---")
        
        # Get SystemController
        controller = self.get_system_controller()
        
        if not controller:
            st.error("⚠️ SystemController not available")
            return
        
        # System Status
        st.markdown("### 📊 System Status")
        
        try:
            status = controller.get_system_status()
            
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric(
                    "System Status",
                    "🟢 OPERATIONAL" if status["system_status"] == "operational" else "🔴 ERROR",
                    delta=None
                )
            
            with col2:
                audit_status = status["components"]["audit_trail"]
                st.metric(
                    "Audit Trail",
                    "✅ VALID" if audit_status["integrity_valid"] else "❌ COMPROMISED",
                    delta=f"{audit_status['total_entries']} entries"
                )
            
            with col3:
                gmail_status = status["components"]["gmail_service"]
                st.metric(
                    "Gmail Service",
                    "✅ HEALTHY" if gmail_status["status"] == "healthy" else "❌ ERROR",
                    delta=None
                )
            
            with col4:
                alert_status = status["components"]["alert_manager"]
                st.metric(
                    "Alert Manager",
                    "✅ HEALTHY" if alert_status["status"] == "healthy" else "❌ ERROR",
                    delta=f"{alert_status['total_alerts']} alerts"
                )
            
            # Detailed Audit Integrity
            st.markdown("### 🔍 Audit Integrity Verification")
            
            audit_integrity = controller.audit_logger.audit.verify_chain_integrity()
            
            if audit_integrity["valid"]:
                st.success("✅ Audit chain integrity is VALID")
            else:
                st.error("❌ Audit chain integrity COMPROMISED")
                st.error(audit_integrity["message"])
                
                if audit_integrity.get("tampered_entries"):
                    st.markdown("**🚨 Tampered Entries:**")
                    for entry in audit_integrity["tampered_entries"]:
                        st.error(f"Entry {entry['index']}: {entry['issue']}")
                
                if audit_integrity.get("broken_links"):
                    st.markdown("**🔗 Broken Links:**")
                    for link in audit_integrity["broken_links"]:
                        st.error(f"Entry {link['index']}: {link['issue']}")
            
            # Recent Audit Entries
            st.markdown("### 📝 Recent Audit Entries")
            
            recent_entries = controller.audit_logger.audit.chain[-10:]  # Last 10 entries
            if recent_entries:
                for entry in reversed(recent_entries):
                    with st.expander(f"📋 [{entry['index']}] {entry['action']} - {entry['case_id']}"):
                        st.markdown(f"**Timestamp:** {entry['timestamp']}")
                        st.markdown(f"**User:** {entry['user']}")
                        st.markdown(f"**Action:** {entry['action']}")
                        st.markdown(f"**Case ID:** {entry['case_id']}")
                        st.markdown(f"**Hash:** `{entry['hash'][:16]}...`")
                        
                        if entry.get('details'):
                            st.markdown("**Details:**")
                            st.json(entry['details'])
            
            # Test Transaction Processing
            st.markdown("### 🧪 Test Transaction Processing")
            
            if st.button("🔄 Process Test Transaction", type="primary"):
                with st.spinner("Processing test transaction..."):
                    test_transaction = {
                        'transaction_id': f'TEST-{datetime.now().strftime("%Y%m%d%H%M%S")}',
                        'customer_id': 'CUST-TEST-001',
                        'amount': 25000,
                        'transaction_type': 'wire_transfer',
                        'timestamp': datetime.utcnow().isoformat()
                    }
                    
                    result = controller.process_transaction(test_transaction, user='streamlit_test')
                    
                    st.success("✅ Test transaction processed successfully!")
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown("**Processing Results:**")
                        st.json(result)
                    
                    with col2:
                        st.markdown("**Audit Entries Created:**")
                        case_history = controller.audit_logger.audit.get_case_history(result['case_id'])
                        for entry in case_history:
                            st.markdown(f"- {entry['action']}: {entry['timestamp']}")
            
        except Exception as e:
            st.error(f"❌ Error loading system status: {str(e)}")
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    def run(self) -> None:
        """Main application runner"""
        try:
            # Configure page
            self.configure_page()
            
            # Apply styling
            self.apply_enterprise_styling()
            
            # Initialize session
            self.session_manager.initialize_session()
            
            # Validate session
            validation = self.session_manager.validate_session_integrity()
            if not validation['is_valid']:
                st.error("Session validation failed. Please refresh the page.")
                return
            
            # Render header
            self.render_header()
            
            # Render sidebar
            self.render_sidebar()
            
            # Route to appropriate page
            current_page = self.session_manager.get_session_info()['current_page']
            
            if current_page == "🏠 Dashboard":
                self.render_dashboard_page()
            elif current_page == "📊 Case Analysis":
                self.render_analysis_page()
            elif current_page == "✍️ SAR Generator":
                self.render_generator_page()
            elif current_page == "🔐 Audit Trail":
                self.render_audit_page()
            elif current_page == "🧠 System Controller":
                self.render_system_controller_page()
            elif current_page == "📧 Alerts":
                self.render_alerts_page()
            elif current_page == "📈 Analytics":
                self.render_analytics_page()
            
            # Render footer
            self.render_footer()
            
            # Clean up expired data
            self.session_manager.cleanup_expired_data()
            
        except Exception as e:
            self.error_handler.handle_exception(e, "main_application", True)

# Main execution
if __name__ == "__main__":
    app = ProofSARApp()
    app.run()