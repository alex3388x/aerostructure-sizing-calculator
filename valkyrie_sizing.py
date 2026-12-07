import numpy as np


def isa_atmosphere(h_m: float) -> tuple[float, float, float, float]:
    """ISA Troposphere model (h <= 11,000 m). Returns (T [K], P [Pa], rho [kg/m^3], a [m/s])."""
    h_clamped = max(0.0, min(float(h_m), 11000.0))
    T0, P0, L, R, gamma = 288.15, 101325.0, 0.0065, 287.05, 1.4
    T = T0 - L * h_clamped
    P = P0 * (T / T0) ** (9.80665 / (R * L))
    rho = P / (R * T)
    a = float(np.sqrt(gamma * R * T))
    return float(T), float(P), float(rho), a


def calc_barrowman_cp(
    D: float,
    L_nose: float,
    nose_type: str,
    N_fins: int,
    c_root: float,
    c_tip: float,
    b_span: float,
    x_sweep: float,
    x_fin_le: float,
    x_cg: float,
    mach: float = 0.0,
) -> dict:
    """Analytical Subsonic Barrowman CP + Supersonic (M >= 1.15) Ackeret Mach-shifted CP."""
    R = D / 2.0

    # 1. Subsonic Nosecone
    cna_nose = 2.0
    nt = nose_type.lower()
    if nt == "ogive":
        x_nose = 0.466 * L_nose
    elif nt == "cone":
        x_nose = 0.666 * L_nose
    else:  # vonKarman / parabolic
        x_nose = 0.500 * L_nose

    # 2. Subsonic Trapezoidal Fins with Body Interference
    l_f = np.sqrt(b_span**2 + (x_sweep + 0.5 * (c_tip - c_root)) ** 2)
    cna_fins = (4.0 * N_fins * (b_span / D) ** 2) / (
        1.0 + np.sqrt(1.0 + (2.0 * l_f / (c_root + c_tip)) ** 2)
    )
    k_fb = 1.0 + (R / (b_span + R))
    cna_fins_body = k_fb * cna_fins

    x_fins = (
        x_fin_le
        + (x_sweep / 3.0) * ((c_root + 2.0 * c_tip) / (c_root + c_tip))
        + (1.0 / 6.0) * (c_root + c_tip - (c_root * c_tip) / (c_root + c_tip))
    )

    x_cp_sub = (cna_nose * x_nose + cna_fins_body * x_fins) / (cna_nose + cna_fins_body)
    sm_sub = (x_cp_sub - x_cg) / D

    # 3. Supersonic Correction (Ackeret linear theory for M >= 1.15)
    is_supersonic = mach >= 1.15
    if is_supersonic:
        beta = np.sqrt(mach**2 - 1.0)
        S_fin_single = 0.5 * (c_root + c_tip) * b_span
        A_ref = np.pi * R**2
        cna_fins_sup = (N_fins / 2.0) * (4.0 / beta) * (S_fin_single / A_ref) * k_fb
        mac = (2.0 / 3.0) * (c_root + c_tip - (c_root * c_tip) / (c_root + c_tip))
        x_fins_sup = x_fins + 0.25 * mac
        x_nose_sup = 0.666 * L_nose if nt == "cone" else 0.540 * L_nose

        x_cp_sup = (cna_nose * x_nose_sup + cna_fins_sup * x_fins_sup) / (cna_nose + cna_fins_sup)
        sm_sup = (x_cp_sup - x_cg) / D
    else:
        x_cp_sup = x_cp_sub
        sm_sup = sm_sub

    governing_sm = sm_sup if is_supersonic else sm_sub
    return {
        "x_cp_m": float(x_cp_sub),
        "static_margin_cal": float(sm_sub),
        "is_supersonic": bool(is_supersonic),
        "x_cp_sup_m": float(x_cp_sup),
        "static_margin_sup_cal": float(sm_sup),
        "passed": 1.5 <= governing_sm <= 2.5,
    }


def calc_von_karman(L_nose: float, D: float, C: float = 0.0, num_points: int = 200) -> dict:
    """Haack Series nosecone geometry (C=0 for Von Karman)."""
    R = D / 2.0
    x = np.linspace(0.0, L_nose, num_points)
    theta = np.arccos(np.clip(1.0 - (2.0 * x / L_nose), -1.0, 1.0))
    inside = np.maximum(0.0, theta - 0.5 * np.sin(2.0 * theta) + C * (np.sin(theta) ** 3))
    y = (R / np.sqrt(np.pi)) * np.sqrt(inside)

    fineness = L_nose / D
    volume = float(np.trapezoid(np.pi * y**2, x))
    dy_dx = np.gradient(y, x)
    surface_area = float(np.trapezoid(2.0 * np.pi * y * np.sqrt(1.0 + dy_dx**2), x))

    return {
        "nose_fineness": float(fineness),
        "volume_liters": volume * 1000.0,
        "surface_area_m2": surface_area,
        "passed": fineness >= 3.0,
    }


def calc_fin_flutter(
    c_root: float,
    c_tip: float,
    b_span: float,
    t_fin: float,
    G_fin: float,
    v_max: float,
    h_vmax: float,
    sf_target: float = 1.35,
) -> dict:
    """NACA TN 4197 / Apogee Newsletter #291 Fin Flutter velocity and reverse-sized thickness."""
    _, P, _, a = isa_atmosphere(h_vmax)
    p_ratio = P / 101325.0

    S_fin = 0.5 * (c_root + c_tip) * b_span
    AR = (b_span**2) / S_fin
    lam = c_tip / c_root

    geom_factor = (1.337 * (AR**3) * p_ratio * (lam + 1.0)) / (2.0 * (AR + 2.0))
    v_flutter = a * np.sqrt((G_fin / 101325.0) * ((t_fin / c_root) ** 3) / geom_factor)
    sf_actual = v_flutter / v_max

    v_req = v_max * sf_target
    t_min = c_root * (((v_req / a) ** 2) * geom_factor / (G_fin / 101325.0)) ** (1.0 / 3.0)

    return {
        "v_flutter_ms": float(v_flutter),
        "mach_flutter": float(v_flutter / a),
        "safety_factor": float(sf_actual),
        "t_min_mm": float(t_min * 1000.0),
        "t_rec_range_mm": f"{t_min * 1000.0 * 1.10:.2f} - {t_min * 1000.0 * 1.35:.2f}",
        "passed": bool(sf_actual >= sf_target),
    }


def calc_aero_and_rail(
    v_max: float,
    h_vmax: float,
    F_thrust_avg: float,
    m_wet: float,
    L_rail: float,
) -> dict:
    """Dynamic pressure q_max, launch TWR, and off-rail exit velocity."""
    _, _, rho, a = isa_atmosphere(h_vmax)
    q_max = 0.5 * rho * (v_max**2)
    mach_max = v_max / a

    g = 9.81
    F_friction = 0.02 * m_wet * g
    a_avg = max(0.0, (F_thrust_avg - m_wet * g - F_friction) / m_wet)
    v_rail = float(np.sqrt(2.0 * a_avg * L_rail))
    twr = F_thrust_avg / (m_wet * g)

    return {
        "q_max_kpa": float(q_max / 1000.0),
        "q_max_pa": float(q_max),
        "mach_max": float(mach_max),
        "v_rail_ms": v_rail,
        "twr": float(twr),
        "passed": bool(v_rail >= 18.0 and twr >= 5.0),
    }


def calc_tube_buckling(
    D: float,
    t_wall: float,
    L_bay: float,
    E_tube: float,
    F_thrust_peak: float,
    q_max_pa: float,
    Cd: float = 0.75,
    nu: float = 0.30,
    gamma: float = 0.30,
    K: float = 1.0,
    sf_target: float = 2.0,
) -> dict:
    """Local thin-shell buckling (NASA SP-8007) & global Euler column buckling."""
    A_ref = np.pi * (D / 2.0) ** 2
    P_applied = F_thrust_peak + (q_max_pa * A_ref * Cd)

    P_cr_shell = gamma * (2.0 * np.pi * E_tube * (t_wall**2)) / np.sqrt(3.0 * (1.0 - nu**2))

    D_in = D - 2.0 * t_wall
    I_area = (np.pi / 64.0) * (D**4 - D_in**4)
    P_cr_column = (np.pi**2 * E_tube * I_area) / ((K * L_bay) ** 2)

    P_cr = min(P_cr_shell, P_cr_column)
    sf_actual = P_cr / P_applied

    A_wall = np.pi * (D - t_wall) * t_wall
    sigma_axial_mpa = (P_applied / A_wall) / 1e6

    P_req = P_applied * sf_target
    t_min_shell = np.sqrt((P_req * np.sqrt(3.0 * (1.0 - nu**2))) / (gamma * 2.0 * np.pi * E_tube))

    return {
        "P_applied_N": float(P_applied),
        "P_cr_shell_kN": float(P_cr_shell / 1000.0),
        "P_cr_column_kN": float(P_cr_column / 1000.0),
        "sigma_axial_mpa": float(sigma_axial_mpa),
        "safety_factor": float(sf_actual),
        "t_min_mm": float(t_min_shell * 1000.0),
        "passed": bool(sf_actual >= sf_target),
    }


def calc_recovery_and_ports(
    D: float,
    t_wall: float,
    m_dry: float,
    n_shock: float,
    d_pin: float,
    N_pins: int,
    tau_pin: float,
    L_av_bay: float,
    N_ports: int,
    sf_ejection: float = 1.75,
    k_vent: float = 0.07874,
) -> dict:
    """Parachute opening snatch load, shear pin ejection pressure, and static vent sizing."""
    D_in = D - 2.0 * t_wall
    A_bay = np.pi * (D_in / 2.0) ** 2

    F_snatch = m_dry * 9.81 * n_shock

    A_pin = np.pi * (d_pin**2) / 4.0
    F_shear_total = N_pins * tau_pin * A_pin
    P_ejection_pa = (F_shear_total * sf_ejection) / A_bay

    V_bay_gross = A_bay * L_av_bay
    A_vent_total = k_vent * V_bay_gross
    d_port_m = np.sqrt((4.0 * A_vent_total) / (np.pi * N_ports))

    return {
        "F_snatch_N": float(F_snatch),
        "F_shear_total_N": float(F_shear_total),
        "P_ejection_kpa": float(P_ejection_pa / 1000.0),
        "P_ejection_psi": float(P_ejection_pa / 6894.76),
        "V_bay_cm3": float(V_bay_gross * 1e6),
        "d_port_mm": float(d_port_m * 1000.0),
        "passed": bool(d_port_m * 1000.0 >= 2.0),
    }


def run_full_analysis(params: dict) -> dict:
    """Master entry point taking a clean dictionary of UI inputs and returning all results."""
    aero = calc_aero_and_rail(
        v_max=params["v_max"],
        h_vmax=params["h_vmax"],
        F_thrust_avg=params["F_thrust_avg"],
        m_wet=params["m_wet"],
        L_rail=params["L_rail"],
    )
    barrowman = calc_barrowman_cp(
        D=params["D"],
        L_nose=params["L_nose"],
        nose_type=params["nose_type"],
        N_fins=int(params["N_fins"]),
        c_root=params["c_root"],
        c_tip=params["c_tip"],
        b_span=params["b_span"],
        x_sweep=params["x_sweep"],
        x_fin_le=params["x_fin_le"],
        x_cg=params["x_cg"],
        mach=aero["mach_max"],
    )
    nose = calc_von_karman(L_nose=params["L_nose"], D=params["D"])
    flutter = calc_fin_flutter(
        c_root=params["c_root"],
        c_tip=params["c_tip"],
        b_span=params["b_span"],
        t_fin=params["t_fin"],
        G_fin=params["G_fin"],
        v_max=params["v_max"],
        h_vmax=params["h_vmax"],
        sf_target=params["sf_flutter"],
    )
    buckling = calc_tube_buckling(
        D=params["D"],
        t_wall=params["t_wall"],
        L_bay=params["L_bay"],
        E_tube=params["E_tube"],
        F_thrust_peak=params["F_thrust_peak"],
        q_max_pa=aero["q_max_pa"],
        Cd=params.get("Cd", 0.75),
        nu=params.get("nu", 0.30),
        gamma=params.get("gamma", 0.30),
        K=params.get("K", 1.0),
        sf_target=params["sf_buckling"],
    )
    recovery = calc_recovery_and_ports(
        D=params["D"],
        t_wall=params["t_wall"],
        m_dry=params["m_dry"],
        n_shock=params["n_shock"],
        d_pin=params["d_pin"],
        N_pins=int(params["N_pins"]),
        tau_pin=params["tau_pin"],
        L_av_bay=params["L_av_bay"],
        N_ports=int(params["N_ports"]),
        sf_ejection=params.get("sf_ejection", 1.75),
        k_vent=params.get("k_vent", 0.07874),
    )

    return {
        "fineness_total": params["L_total"] / params["D"],
        "aero": aero,
        "barrowman": barrowman,
        "nose": nose,
        "flutter": flutter,
        "buckling": buckling,
        "recovery": recovery,
    }
