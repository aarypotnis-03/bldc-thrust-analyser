# ==========================================
# CLASSIC LABVIEW-STYLE STYLESHEETS
# ==========================================

STYLE_BUTTON_CLASSIC = """
    QPushButton {
        background-color: #E0E0E0;
        border: 2px outset #FFFFFF;
        color: black;
        font-weight: bold;
        font-size: 11px;
        padding: 4px 10px;
        min-height: 20px;
    }
    QPushButton:hover {
        background-color: #EEEEEE;
    }
    QPushButton:pressed {
        border: 2px inset #FFFFFF;
        background-color: #CCCCCC;
    }
    QPushButton:disabled {
        color: #808080;
        border: 2px outset #EEEEEE;
        background-color: #D3D3D3;
    }
"""

STYLE_BUTTON_CONNECT = """
    QPushButton {
        background-color: #E0E0E0;
        border: 2px outset #FFFFFF;
        color: #059669;
        font-weight: bold;
        font-size: 11px;
        padding: 4px 10px;
        min-height: 20px;
    }
    QPushButton:hover {
        background-color: #059669;
        color: white;
    }
    QPushButton:pressed {
        border: 2px inset #FFFFFF;
        background-color: #047857;
    }
"""

STYLE_BUTTON_DISCONNECT = """
    QPushButton {
        background-color: #E0E0E0;
        border: 2px outset #FFFFFF;
        color: #DC2626;
        font-weight: bold;
        font-size: 11px;
        padding: 4px 10px;
        min-height: 20px;
    }
    QPushButton:hover {
        background-color: #DC2626;
        color: white;
    }
    QPushButton:pressed {
        border: 2px inset #FFFFFF;
        background-color: #991B1B;
    }
"""

STYLE_BUTTON_SWEEP_START = """
    QPushButton {
        background-color: #E0E0E0;
        border: 2px outset #FFFFFF;
        color: #2563EB;
        font-weight: bold;
        font-size: 11px;
        padding: 4px 10px;
        min-height: 20px;
    }
    QPushButton:hover {
        background-color: #2563EB;
        color: white;
    }
    QPushButton:pressed {
        border: 2px inset #FFFFFF;
        background-color: #1E3A8A;
    }
    QPushButton:disabled {
        color: #808080;
        border: 2px outset #EEEEEE;
        background-color: #D3D3D3;
    }
"""

STYLE_BUTTON_SWEEP_ACTIVE = """
    QPushButton {
        background-color: #1E3A8A;
        border: 2px inset #FFFFFF;
        color: #60A5FA;
        font-weight: bold;
        font-size: 11px;
        padding: 4px 10px;
        min-height: 20px;
    }
"""

STYLE_BUTTON_KILL = """
    QPushButton {
        background-color: #DC2626;
        border: 2px outset #FFFFFF;
        color: white;
        font-weight: bold;
        font-size: 12px;
        padding: 6px 14px;
        min-height: 22px;
    }
    QPushButton:hover {
        background-color: #B91C1C;
    }
    QPushButton:pressed {
        border: 2px inset #FFFFFF;
        background-color: #7F1D1D;
    }
    QPushButton:disabled {
        background-color: #CCCCCC;
        color: #808080;
        border: 2px outset #EEEEEE;
    }
"""

STYLE_LED_OFF = "border: 1px solid #808080; border-radius: 5px; background-color: #555555;"
STYLE_LED_ON = "border: 1px solid #808080; border-radius: 5px; background-color: #00FF00; min-width: 10px; min-height: 10px;"
STYLE_LED_WARN = "border: 1px solid #808080; border-radius: 5px; background-color: #FF9100; min-width: 10px; min-height: 10px;"
STYLE_LED_ERROR = "border: 1px solid #808080; border-radius: 5px; background-color: #FF0000; min-width: 10px; min-height: 10px;"
