"""Dark midnight-indigo & neon gradient SaaS design system CSS."""

SAAS_CSS = """
<style>
    /* Global Deep Midnight Indigo Workspace */
    .stApp {
        background: radial-gradient(circle at 15% 10%, #191247 0%, #0C0A24 45%, #09071C 100%);
        color: #F8FAFC;
        font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }

    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1380px;
    }

    /* Hide default white top header bar */
    header[data-testid="stHeader"] {
        background: rgba(12, 10, 36, 0.7);
        backdrop-filter: blur(8px);
    }

    /* Deep Purple-Navy Sidebar */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #130E36 0%, #0D0926 100%);
        border-right: 1px solid #261E54;
    }
    section[data-testid="stSidebar"] hr {
        border-color: #261E54;
        margin: 0.9rem 0;
    }

    /* Sidebar Brand */
    .tms-brand-wrap {
        display: flex;
        align-items: center;
        gap: 0.7rem;
        padding: 0.3rem 0.15rem 0.4rem 0.15rem;
    }
    .tms-brand-logo {
        width: 34px;
        height: 34px;
        border-radius: 10px;
        background: linear-gradient(135deg, #EC4899 0%, #8B5CF6 50%, #22D3EE 100%);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        color: #FFFFFF !important;
        font-size: 1rem;
        flex-shrink: 0;
        box-shadow: 0 4px 14px rgba(236, 72, 153, 0.35);
    }
    .tms-brand-title {
        font-size: 0.96rem;
        font-weight: 800;
        letter-spacing: 0.05em;
        color: #FFFFFF !important;
        line-height: 1.15;
    }
    .tms-brand-sub {
        font-size: 0.72rem;
        color: #94A3B8 !important;
        line-height: 1.25;
        margin-top: 0.15rem;
    }

    /* Sidebar Navigation Buttons (Zero Radio Circles) */
    section[data-testid="stSidebar"] .stButton > button {
        justify-content: flex-start !important;
        text-align: left !important;
        padding: 0.58rem 0.9rem !important;
        border-radius: 10px !important;
        font-size: 0.88rem !important;
        transition: all 0.16s ease !important;
        margin-bottom: 0.1rem !important;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {
        background-color: transparent !important;
        border: 1px solid transparent !important;
        color: #B8B3D8 !important;
        font-weight: 500 !important;
        box-shadow: none !important;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
        background-color: rgba(139, 92, 246, 0.16) !important;
        border-color: rgba(139, 92, 246, 0.3) !important;
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background: linear-gradient(90deg, #EC4899 0%, #8B5CF6 52%, #22D3EE 100%) !important;
        border: 1px solid rgba(255, 255, 255, 0.18) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        box-shadow: 0 4px 16px rgba(139, 92, 246, 0.38) !important;
    }

    /* Minimalist Sidebar Footer */
    .tms-sidebar-footer-min {
        font-size: 0.76rem;
        color: #7C77A6;
        padding: 0.35rem 0.25rem;
        line-height: 1.45;
    }

    /* Page Headers */
    .tms-page-header {
        margin-bottom: 1.1rem;
    }
    .tms-page-title {
        font-size: 1.85rem;
        font-weight: 750;
        color: #FFFFFF;
        letter-spacing: -0.02em;
        margin: 0;
    }
    .tms-page-subtitle {
        font-size: 0.94rem;
        color: #A5A1C2;
        margin-top: 0.25rem;
        margin-bottom: 0;
    }

    /* Context Strip */
    .tms-context-strip {
        display: flex;
        flex-wrap: wrap;
        gap: 0.55rem;
        align-items: center;
        background-color: #17123C;
        border: 1px solid #2B2261;
        border-radius: 12px;
        padding: 0.65rem 1rem;
        margin-bottom: 1.2rem;
        box-shadow: 0 6px 20px rgba(6, 4, 22, 0.35);
    }
    .tms-context-pill {
        background-color: #221B54;
        color: #CBD5E1;
        border: 1px solid #342A78;
        border-radius: 8px;
        padding: 0.25rem 0.65rem;
        font-size: 0.8rem;
        font-weight: 500;
    }
    .tms-context-pill strong {
        color: #FFFFFF;
    }

    /* Equal-Height KPI Grid */
    .tms-kpi-grid {
        display: grid;
        gap: 0.9rem;
        margin-bottom: 1rem;
        align-items: stretch;
    }
    .tms-kpi-grid-6 {
        grid-template-columns: repeat(6, minmax(0, 1fr));
    }
    .tms-kpi-grid-4 {
        grid-template-columns: repeat(4, minmax(0, 1fr));
    }
    @media (max-width: 1200px) {
        .tms-kpi-grid-6 {
            grid-template-columns: repeat(3, minmax(0, 1fr));
        }
    }
    @media (max-width: 768px) {
        .tms-kpi-grid-6, .tms-kpi-grid-4 {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }

    /* Uniform KPI Cards */
    .tms-kpi-card {
        background: linear-gradient(165deg, #1E174E 0%, #16113A 100%);
        border: 1px solid #2E2469;
        border-radius: 16px;
        padding: 1rem 1.05rem;
        box-shadow: 0 8px 24px rgba(5, 3, 20, 0.42);
        transition: transform 0.16s ease, border-color 0.16s ease;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 138px;
        height: 100%;
    }
    .tms-kpi-card:hover {
        transform: translateY(-2px);
        border-color: #7C3AED;
    }
    .tms-kpi-top {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 0.4rem;
        margin-bottom: 0.5rem;
    }
    .tms-kpi-label {
        font-size: 0.72rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #A5A1C2;
        line-height: 1.25;
    }
    .tms-kpi-icon {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 28px;
        height: 28px;
        border-radius: 8px;
        flex-shrink: 0;
        background: linear-gradient(135deg, rgba(236, 72, 153, 0.22), rgba(34, 211, 238, 0.22));
        border: 1px solid rgba(168, 85, 247, 0.4);
        color: #F0ABFC;
        font-size: 0.72rem;
        font-weight: 700;
    }
    .tms-kpi-value {
        font-size: clamp(1.05rem, 1.45vw, 1.38rem);
        font-weight: 750;
        color: #FFFFFF;
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .tms-kpi-sub {
        font-size: 0.75rem;
        color: #94A3B8;
        margin-top: 0.35rem;
        line-height: 1.3;
    }

    /* Surface Cards & Containers */
    .tms-surface-card {
        background: linear-gradient(165deg, #1B1547 0%, #151036 100%);
        border: 1px solid #2D2366;
        border-radius: 16px;
        padding: 1.25rem 1.4rem;
        box-shadow: 0 8px 24px rgba(5, 3, 20, 0.4);
        margin-bottom: 1rem;
    }
    .tms-card-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: #FFFFFF;
        margin-bottom: 0.5rem;
    }
    .tms-card-body {
        color: #CBD5E1;
        line-height: 1.6;
        margin: 0;
    }
    .tms-muted {
        color: #94A3B8;
        font-size: 0.8rem;
    }

    /* Streamlit Bordered Containers & Forms */
    div[data-testid="stVerticalBlockBorderWrapper"] > div {
        border-color: #2B2261 !important;
        background-color: #16113A;
        border-radius: 16px !important;
    }
    div[data-testid="stForm"] {
        background-color: #17123C;
        border: 1px solid #2D2366;
        border-radius: 16px;
        box-shadow: 0 8px 24px rgba(5, 3, 20, 0.4);
    }
    div[data-testid="stExpander"] {
        background-color: #17123C;
        border: 1px solid #2D2366;
        border-radius: 12px;
    }

    /* Semantic Badges */
    .tms-badge {
        display: inline-block;
        padding: 0.22rem 0.7rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.02em;
    }
    .badge-green {
        background-color: rgba(34, 211, 238, 0.14);
        color: #22D3EE;
        border: 1px solid rgba(34, 211, 238, 0.4);
    }
    .badge-amber {
        background-color: rgba(245, 158, 11, 0.16);
        color: #FBBF24;
        border: 1px solid rgba(251, 191, 36, 0.4);
    }
    .badge-red {
        background-color: rgba(236, 72, 153, 0.16);
        color: #F472B6;
        border: 1px solid rgba(244, 114, 182, 0.4);
    }
    .badge-indigo {
        background-color: rgba(139, 92, 246, 0.2);
        color: #C4B5FD;
        border: 1px solid rgba(167, 139, 250, 0.4);
    }

    /* Horizontal Compact Stepper */
    .tms-stepper {
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        gap: 0.6rem;
        margin-bottom: 1.1rem;
    }
    .tms-step-pill {
        border-radius: 10px;
        padding: 0.6rem 0.75rem;
        font-size: 0.8rem;
        text-align: center;
        font-weight: 600;
    }
    .tms-step-done {
        background-color: rgba(34, 211, 238, 0.14);
        color: #22D3EE;
        border: 1px solid rgba(34, 211, 238, 0.35);
    }
    .tms-step-active {
        background: linear-gradient(90deg, rgba(236, 72, 153, 0.24), rgba(139, 92, 246, 0.28));
        color: #FFFFFF;
        border: 1px solid rgba(236, 72, 153, 0.6);
    }
    .tms-step-pending {
        background-color: #16113A;
        color: #7C77A6;
        border: 1px solid #2A215E;
    }

    /* Primary Gradient Buttons (Main Workspace) */
    .stMainBlockContainer .stButton > button[kind="primary"],
    .stFormSubmitButton > button[kind="primary"] {
        background: linear-gradient(90deg, #9333EA 0%, #EC4899 100%);
        border: none;
        color: #FFFFFF;
        font-weight: 650;
        border-radius: 10px;
        box-shadow: 0 4px 16px rgba(147, 51, 234, 0.38);
        transition: all 0.16s ease;
    }
    .stMainBlockContainer .stButton > button[kind="primary"]:hover,
    .stFormSubmitButton > button[kind="primary"]:hover {
        background: linear-gradient(90deg, #A855F7 0%, #F472B6 100%);
        box-shadow: 0 6px 20px rgba(236, 72, 153, 0.45);
        transform: translateY(-1px);
    }
    .stMainBlockContainer .stButton > button[kind="secondary"] {
        background-color: #1B1547;
        border: 1px solid #352B75;
        color: #E2E8F0;
        border-radius: 10px;
        font-weight: 500;
        transition: all 0.16s ease;
    }
    .stMainBlockContainer .stButton > button[kind="secondary"]:hover {
        border-color: #22D3EE;
        color: #FFFFFF;
        background-color: #221B54;
    }
    .stDownloadButton > button {
        background-color: #221B54;
        border: 1px solid #3B2F85;
        color: #F8FAFC;
        border-radius: 10px;
    }
    .stDownloadButton > button:hover {
        border-color: #22D3EE;
        color: #22D3EE;
    }

    /* Polished Form Inputs & Selectboxes */
    div[data-baseweb="input"] > div,
    div[data-baseweb="textarea"] > div,
    div[data-baseweb="select"] > div {
        background-color: #110D2E !important;
        border: 1px solid #31276B !important;
        border-radius: 10px !important;
        color: #F8FAFC !important;
    }
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="textarea"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within {
        border-color: #8B5CF6 !important;
        box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.25) !important;
    }

    /* Sidebar Status Card */
    .tms-sidebar-status {
        background: rgba(23, 18, 60, 0.85);
        border: 1px solid #2C2363;
        border-radius: 12px;
        padding: 0.75rem 0.85rem;
        margin-top: 0.4rem;
        margin-bottom: 0.5rem;
        font-size: 0.76rem;
        color: #CBD5E1;
    }
    .tms-status-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 0.35rem;
    }
    .tms-status-row:last-child {
        margin-bottom: 0;
    }
    .tms-dot-ok {
        display: inline-block;
        width: 7px;
        height: 7px;
        border-radius: 999px;
        background-color: #22D3EE;
        box-shadow: 0 0 8px #22D3EE;
        margin-right: 0.35rem;
    }
    .tms-dot-warn {
        display: inline-block;
        width: 7px;
        height: 7px;
        border-radius: 999px;
        background-color: #FBBF24;
        box-shadow: 0 0 8px #FBBF24;
        margin-right: 0.35rem;
    }

    /* Hero Onboarding & Snapshot Cards */
    .tms-hero {
        background: linear-gradient(135deg, rgba(139, 92, 246, 0.16) 0%, rgba(236, 72, 153, 0.10) 50%, rgba(34, 211, 238, 0.10) 100%);
        border: 1px solid #3A2E7A;
        border-radius: 18px;
        padding: 1.5rem 1.6rem;
        margin-bottom: 1.1rem;
        box-shadow: 0 12px 32px rgba(5, 3, 20, 0.45);
    }
    .tms-hero-title {
        font-size: 1.32rem;
        font-weight: 750;
        color: #FFFFFF;
        margin-bottom: 0.35rem;
    }
    .tms-hero-sub {
        color: #CBD5E1;
        font-size: 0.92rem;
        line-height: 1.55;
        margin-bottom: 1rem;
    }
    .tms-flow-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.75rem;
    }
    @media (max-width: 768px) {
        .tms-flow-grid {
            grid-template-columns: 1fr;
        }
    }
    .tms-flow-step {
        background: rgba(17, 13, 46, 0.72);
        border: 1px solid #2F2569;
        border-radius: 12px;
        padding: 0.8rem 0.9rem;
    }
    .tms-flow-step-num {
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #22D3EE;
        margin-bottom: 0.2rem;
    }
    .tms-flow-step-title {
        font-size: 0.92rem;
        font-weight: 700;
        color: #FFFFFF;
        margin-bottom: 0.2rem;
    }
    .tms-flow-step-desc {
        font-size: 0.78rem;
        color: #94A3B8;
        line-height: 1.4;
    }
</style>
"""
