import os
from io import BytesIO

# Default pre-rendered SVG fallback
from latex_svgs import LATEX_SVGS

def get_rendered_formulas():
    try:
        import sympy as sp
        import matplotlib
        # Headless Agg backend prevents popping windows or canvas thread issues in Qt
        matplotlib.use('Agg')
        matplotlib.rcParams['mathtext.fontset'] = 'cm'
        matplotlib.rcParams['axes.unicode_minus'] = False
        import matplotlib.pyplot as plt
        
        # 1. Define UAV formulas symbolically using SymPy
        P_e = sp.Symbol('P_e')
        V = sp.Symbol('V')
        I = sp.Symbol('I')
        eq_power = sp.Eq(P_e, V * I)
        
        T_g = sp.Symbol('T_g')
        ADC_raw = sp.Symbol('ADC_{raw}')
        ADC_tare = sp.Symbol('ADC_{tare}')
        CF = sp.Symbol('Calibration\\ Factor')
        eq_thrust = sp.Eq(T_g, (ADC_raw - ADC_tare) / CF)
        
        eta = sp.Symbol('eta')
        eq_eff = sp.Eq(eta, T_g / P_e)
        
        t_us = sp.Symbol('t_{us}')
        t_min = sp.Symbol('t_{min}')
        t_max = sp.Symbol('t_{max}')
        D = sp.Symbol('D')
        eq_throttle = sp.Eq(t_us, t_min + D * (t_max - t_min))
        
        DL = sp.Symbol('DL')
        d_prop = sp.Symbol('d_{prop}')
        eq_dl = sp.Eq(DL, T_g / (sp.pi * d_prop**2 / 4))
        
        PL = sp.Symbol('PL')
        P_aero = sp.Symbol('P_{aero}')
        eq_pl = sp.Eq(PL, T_g / P_aero)
        
        v_tip = sp.Symbol('v_{tip}')
        RPM = sp.Symbol('RPM')
        eq_tip = sp.Eq(v_tip, sp.pi * d_prop * RPM / 60)
        
        C_T = sp.Symbol('C_T')
        T_N = sp.Symbol('T_N')
        rho = sp.Symbol('rho')
        n = sp.Symbol('n')
        eq_ct = sp.Eq(C_T, T_N / (rho * n**2 * d_prop**4))
        
        C_P = sp.Symbol('C_P')
        P_W = sp.Symbol('P_W')
        eq_cp = sp.Eq(C_P, P_W / (rho * n**3 * d_prop**5))
        
        v_pitch = sp.Symbol('v_{pitch}')
        p_inch = sp.Symbol('p_{inch}')
        eq_pitch = sp.Eq(v_pitch, (p_inch * 0.0254) * RPM / 60)
        
        TWR = sp.Symbol('TWR')
        N = sp.Symbol('N')
        T_motor_max = sp.Symbol('T_{motor\\_max}')
        m_total = sp.Symbol('m_{total}')
        eq_twr = sp.Eq(TWR, (N * T_motor_max) / m_total)
        
        RPM_noload = sp.Symbol('RPM_{no\\_load}')
        KV = sp.Symbol('KV')
        V_nominal = sp.Symbol('V_{nominal}')
        eq_rpm = sp.Eq(RPM_noload, KV * V_nominal)
        
        t_flight = sp.Symbol('t_{flight}')
        C_ah = sp.Symbol('C_{ah}')
        D_safety = sp.Symbol('D_{safety}')
        I_hover = sp.Symbol('I_{hover}')
        eq_flight = sp.Eq(t_flight, (C_ah * D_safety / I_hover) * 60)
        
        I_esc_limit = sp.Symbol('I_{esc\\_limit}')
        I_motor_max_sym = sp.Symbol('I_{motor\\_max}')
        eq_esc = I_esc_limit >= 1.25 * I_motor_max_sym
        
        tau = sp.Symbol('tau_{roll/pitch}')
        Delta_T = sp.Symbol('\\Delta T')
        L_arm = sp.Symbol('L_{arm}')
        phi = sp.Symbol('phi')
        eq_torque = sp.Eq(tau, Delta_T * L_arm * sp.cos(phi))
        
        I_xx = sp.Symbol('I_{xx}')
        m_motor = sp.Symbol('m_{motor}')
        theta_a = sp.Symbol('theta_a')
        eq_moi = sp.Eq(I_xx, 2 * m_motor * (L_arm * sp.sin(theta_a))**2)
        
        F_d = sp.Symbol('F_d')
        C_D = sp.Symbol('C_D')
        A = sp.Symbol('A')
        v = sp.Symbol('v')
        eq_drag = sp.Eq(F_d, sp.Rational(1, 2) * C_D * rho * A * v**2)
        
        theta_bank = sp.Symbol('theta_{bank}')
        g = sp.Symbol('g')
        R = sp.Symbol('R')
        eq_bank = sp.Eq(theta_bank, sp.atan(v**2 / (g * R)))
        
        Re = sp.Symbol('Re')
        c = sp.Symbol('c')
        mu = sp.Symbol('mu')
        eq_reynolds = sp.Eq(Re, (rho * v_tip * c) / mu)
        
        sympy_eqs = {
            "eqn_power": eq_power,
            "eqn_thrust": eq_thrust,
            "eqn_efficiency": eq_eff,
            "eqn_throttle": eq_throttle,
            "eqn_disk_loading": eq_dl,
            "eqn_power_loading": eq_pl,
            "eqn_tip_speed": eq_tip,
            "eqn_ct": eq_ct,
            "eqn_cp": eq_cp,
            "eqn_pitch_speed": eq_pitch,
            "eqn_twr": eq_twr,
            "eqn_rpm_noload": eq_rpm,
            "eqn_flight_time": eq_flight,
            "eqn_esc_limit": eq_esc,
            "eqn_torque": eq_torque,
            "eqn_moi": eq_moi,
            "eqn_drag": eq_drag,
            "eqn_bank_angle": eq_bank,
            "eqn_reynolds": eq_reynolds
        }
        
        rendered_pngs = {}
        for name, expr in sympy_eqs.items():
            # Convert SymPy expression to LaTeX code
            latex_str = sp.latex(expr)
            
            # Create a compact figure to render the math text as PNG
            fig = plt.figure(figsize=(0.1, 0.1))
            plt.axis('off')
            plt.text(0.5, 0.5, f"${latex_str}$", 
                     fontsize=14, 
                     horizontalalignment='center', 
                     verticalalignment='center')
            
            buf = BytesIO()
            fig.savefig(buf, format='png', dpi=200, bbox_inches='tight', pad_inches=0.05, transparent=True)
            plt.close(fig)
            rendered_pngs[name] = buf.getvalue()
            
        print("Successfully rendered LaTeX PNGs dynamically using SymPy and Matplotlib.")
        return "png", rendered_pngs
        
    except Exception as e:
        print(f"SymPy/Matplotlib dynamic rendering failed: {e}. Falling back to pre-rendered SVGs.")
        fallback_bytes = {k: v.encode('utf-8') for k, v in LATEX_SVGS.items()}
        return "svg", fallback_bytes
