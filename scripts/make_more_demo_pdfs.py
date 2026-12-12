"""Builds six more demo chapters into data/demo_pdfs/ (needs: pip install reportlab).
All text is written from scratch (no copyrighted material). Fonts come from data/fonts so it works on Windows too.
Run from the repo root:   python scripts\\make_more_demo_pdfs.py

What each chapter is for in the demo:
  first_order_kinetics        Chemistry notation for the decay-law twin (yellow bridge for a student who knows radioactivity). Grey extension: 2nd order.
  rates_and_arrhenius         Order, molecularity, Arrhenius. High exam heat. Grey extension: steady-state approximation.
  chemistry_first_law_enthalpy  Chemistry sign convention (dU = q + w): the arrow-both-ways markers for a Physics student. Grey extension: Boltzmann.
  gibbs_energy_spontaneity    The "spontaneous" false friend (radioactivity vs Gibbs).
  nuclear_binding_decay_modes Physics, all in syllabus (alpha/beta/gamma, mass defect, binding energy).
  heat_capacities_carnot      Physics notation (mu, P, W by the gas), Cp-Cv, adiabatic processes, Carnot efficiency."""
from pathlib import Path
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "data" / "fonts"
pdfmetrics.registerFont(TTFont("Body", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Bold", str(FONTS / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("Ital", str(FONTS / "DejaVuSans-Oblique.ttf")))

TITLE = ParagraphStyle("t", fontName="Bold", fontSize=20, leading=26, spaceAfter=14, textColor="#1d3b2a")
H = ParagraphStyle("h", fontName="Bold", fontSize=13.5, leading=18, spaceBefore=12, spaceAfter=7, textColor="#1d3b2a")
P = ParagraphStyle("p", fontName="Body", fontSize=10.5, leading=15.5, spaceAfter=9, alignment=TA_JUSTIFY)
EQ = ParagraphStyle("eq", fontName="Ital", fontSize=12, leading=16, alignment=TA_CENTER, spaceBefore=6, spaceAfter=12)


def build(path, title, items, footer):
    def foot(c, d):
        c.setFont("Body", 8); c.setFillGray(0.45)
        c.drawCentredString(A4[0] / 2, 12 * mm, f"{footer}  |  page {d.page}")
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=25 * mm, rightMargin=25 * mm, topMargin=22 * mm, bottomMargin=24 * mm, title=title)
    flow = [Paragraph(title, TITLE)]
    paras = [(kind, Paragraph(text, {"h": H, "p": P, "eq": EQ}[kind])) for kind, text in items]
    i = 0
    while i < len(paras):
        kind, para = paras[i]
        if kind == "h" and i + 1 < len(paras):   # a heading always stays on the same page as what follows it
            flow.append(KeepTogether([para, paras[i + 1][1]])); i += 2
        else:                                    # and a block is never split over two pages
            flow.append(KeepTogether([para])); i += 1
    doc.build(flow, onFirstPage=foot, onLaterPages=foot)


FIRST_ORDER = [
 ("h", "1. What makes a reaction first order?"),
 ("p", "A reaction is first order when its rate is directly proportional to the concentration of one reactant, raised to the power one. If the concentration of that reactant doubles, the rate doubles. The proportionality constant k is called the rate constant, and for a first-order reaction its unit is s⁻¹."),
 ("eq", "rate = −d[A]/dt = k[A]"),
 ("p", "Many everyday changes behave this way, for example the breakdown of dinitrogen pentoxide in the gas phase and the removal of a drug from the bloodstream."),
 ("h", "2. The integrated rate law"),
 ("p", "Integrating the rate law, and writing [A]₀ for the concentration at t = 0, shows that the concentration falls exponentially with time."),
 ("eq", "[A] = [A]₀ e^(−kt)"),
 ("p", "Taking logarithms to base 10 gives the form that is easiest to use in calculations, because 2.303 appears when we convert from natural logarithms."),
 ("eq", "k = (2.303 / t) log([A]₀ / [A])"),
 ("p", "A graph of ln[A] against t is a straight line with slope −k. This straight line is the usual experimental test for first-order behaviour."),
 ("h", "3. Half-life of a first-order reaction"),
 ("p", "The half-life t½ is the time taken for the concentration of the reactant to fall to half of its starting value. Putting [A] = [A]₀/2 in the integrated law gives a very simple result."),
 ("eq", "t½ = 0.693 / k"),
 ("p", "The half-life of a first-order reaction does not depend on the starting concentration. Whether we begin with a large amount or a small amount, it takes the same time to lose half of what is present. After n half-lives the fraction left is (1/2)ⁿ."),
 ("h", "4. Worked examples"),
 ("p", "<b>Example 1.</b> A first-order reaction has a rate constant of 3.0 × 10⁻³ s⁻¹. Find its half-life. <i>Solution.</i> t½ = 0.693 / k = 0.693 / (3.0 × 10⁻³) = 231 s."),
 ("p", "<b>Example 2.</b> In a first-order reaction 80% of the reactant is used up in 40 minutes. Find k. <i>Solution.</i> If [A]₀ = 100 then [A] = 20, so k = (2.303 / 40) log(100 / 20) = (2.303 / 40) × 0.699 ≈ 0.040 min⁻¹."),
 ("h", "5. Extension: second-order reactions"),
 ("p", "When the rate depends on the square of one concentration, the integrated law has a different shape, with the reciprocal of the concentration growing linearly in time. The half-life of such a reaction depends on the starting concentration. Second-order integrated rate laws are not part of the present syllabus."),
]

ARRHENIUS = [
 ("h", "1. Rate of a reaction"),
 ("p", "The rate of a reaction is the change in concentration of a reactant or a product per unit time. Reactant concentrations fall, so a minus sign is used when the rate is written in terms of a reactant, and the rate itself is always positive."),
 ("eq", "r = −Δ[R]/Δt = +Δ[P]/Δt"),
 ("h", "2. Rate law and order"),
 ("p", "The rate law connects the rate to the concentrations of the reactants. The powers of the concentrations in the rate law are found by experiment. They cannot be read off the balanced chemical equation. The order of the reaction is the sum of these powers."),
 ("eq", "rate = k[A]ᵐ[B]ⁿ,   order = m + n"),
 ("p", "In a zero-order reaction the rate does not depend on concentration at all. The reactant then falls in a straight line with time, and the half-life depends on the starting concentration."),
 ("eq", "[A] = [A]₀ − kt"),
 ("h", "3. Molecularity"),
 ("p", "Molecularity is the number of reacting species that collide in a single elementary step. It is always a small whole number, and it is defined only for elementary steps, not for a complicated overall reaction. Order and molecularity are different ideas, and the order may be a fraction or zero."),
 ("h", "4. Temperature and the Arrhenius equation"),
 ("p", "The rate constant increases quickly as the temperature rises. The Arrhenius equation describes this, where A is a constant for the reaction, Eₐ is the activation energy and T is the temperature in kelvin."),
 ("eq", "k = A e^(−Eₐ/RT)"),
 ("p", "The activation energy is the minimum extra energy that colliding molecules need before they can react. A catalyst lowers it by providing a different path for the reaction. It speeds up the reaction but does not change the overall energy change. Comparing the rate constants k₁ and k₂ at two temperatures T₁ and T₂ removes the constant A."),
 ("eq", "log(k₂/k₁) = (Eₐ / 2.303 R)(1/T₁ − 1/T₂)"),
 ("h", "5. Worked example"),
 ("p", "<b>Example 1.</b> A reaction has an activation energy of 50 kJ mol⁻¹. By what factor does k change when the temperature rises from 300 K to 310 K? (R = 8.314 J mol⁻¹ K⁻¹) <i>Solution.</i> log(k₂/k₁) = (50000 / (2.303 × 8.314)) × (1/300 − 1/310) = 2611 × 1.075 × 10⁻⁴ ≈ 0.281, so k₂/k₁ ≈ 1.9. The rate constant nearly doubles. Remember to convert Eₐ from kJ to J."),
 ("h", "6. Extension: complex mechanisms and the steady-state approximation"),
 ("p", "For a reaction with several steps, the concentration of a very reactive intermediate is often assumed to stay almost constant. This steady-state approximation is used to build rate laws for complex mechanisms. It is beyond the level of this syllabus."),
]

CHEM_FIRST_LAW = [
 ("h", "1. Internal energy"),
 ("p", "The internal energy U of a system is its total energy. It is a state function, which means that its change depends only on the initial and final states of the system and not on the path between them."),
 ("eq", "ΔU = U(final) − U(initial)"),
 ("h", "2. The first law of thermodynamics"),
 ("p", "In chemistry we count energy from the point of view of the system. The change in internal energy equals the heat q absorbed by the system plus the work w done on the system. Both q and w are positive when they add energy to the system."),
 ("eq", "ΔU = q + w"),
 ("h", "3. Work of expansion"),
 ("p", "When a gas expands against an external pressure p, it does work on the surroundings, so the system loses energy and w is negative. For a constant external pressure the work is as follows, where ΔV is the change in volume."),
 ("eq", "w = −p ΔV"),
 ("p", "For n moles of an ideal gas expanding reversibly and isothermally from V₁ to V₂, the work done on the gas is given below. It is negative for an expansion."),
 ("eq", "w = −2.303 nRT log(V₂/V₁)"),
 ("h", "4. Enthalpy"),
 ("p", "Most laboratory reactions take place at constant pressure. The enthalpy H is defined so that the heat exchanged at constant pressure is simply the change in H."),
 ("eq", "H = U + pV"),
 ("p", "For a reaction involving gases, the enthalpy change differs from the change in internal energy by a term that depends on the change in the number of moles of gas, Δn(g)."),
 ("eq", "ΔH = ΔU + Δn(g) RT"),
 ("h", "5. Worked examples"),
 ("p", "<b>Example 1.</b> A system absorbs 400 J of heat and does 150 J of work on its surroundings. Find ΔU. <i>Solution.</i> Work done by the system is work done on it with a minus sign, so w = −150 J and ΔU = q + w = 400 − 150 = 250 J."),
 ("p", "<b>Example 2.</b> For N₂(g) + 3H₂(g) → 2NH₃(g) at 300 K, ΔU = −91.7 kJ. Find ΔH. <i>Solution.</i> Δn(g) = 2 − 4 = −2, so ΔH = ΔU + Δn(g)RT = −91.7 + (−2)(8.314 × 10⁻³)(300) ≈ −96.7 kJ."),
 ("h", "6. Extension: the statistical meaning of entropy"),
 ("p", "Boltzmann related the entropy of a system to the number of microscopic arrangements that give the same overall state. A system drifts towards the state with the most arrangements. This statistical approach is not part of the present syllabus."),
]

GIBBS = [
 ("h", "1. What does spontaneous mean?"),
 ("p", "In chemistry a process is called spontaneous if it can take place on its own, without continuous outside help. This word is easy to misread. Spontaneous does not mean fast. Diamond turning into graphite is spontaneous, but it is so slow that nobody ever sees it happen."),
 ("p", "The same word is used for radioactive decay, where it means that the nucleus decays with no outside trigger. In that case it describes a random event and has nothing to do with energy balance. Do not carry the meaning from one subject into the other."),
 ("h", "2. Enthalpy and entropy"),
 ("p", "Two things decide whether a process can happen by itself. Systems tend to give out heat, which is a negative enthalpy change ΔH, and they tend to become more disordered, which is a positive entropy change ΔS. Sometimes these two tendencies pull in opposite directions."),
 ("h", "3. The Gibbs energy"),
 ("p", "The Gibbs energy change combines the two effects in a single quantity. T is the temperature in kelvin, and ΔS is usually given in J K⁻¹ mol⁻¹ while ΔH is in kJ mol⁻¹, so the units must be matched before subtracting."),
 ("eq", "ΔG = ΔH − TΔS"),
 ("p", "A process at constant temperature and pressure is spontaneous when ΔG is negative (ΔG < 0). When ΔG is positive it does not occur by itself, and when ΔG is zero the system is at equilibrium."),
 ("eq", "ΔG = 0 at equilibrium"),
 ("p", "The effect of temperature is easy to see in this equation. If ΔH is positive and ΔS is positive, the process becomes spontaneous only at high temperature, where the TΔS term wins."),
 ("h", "4. Worked examples"),
 ("p", "<b>Example 1.</b> A reaction has ΔH = −40 kJ mol⁻¹ and ΔS = −100 J K⁻¹ mol⁻¹ at 300 K. Is it spontaneous? <i>Solution.</i> ΔG = ΔH − TΔS = −40 − (300 × (−0.100)) = −40 + 30 = −10 kJ mol⁻¹. It is negative, so the reaction is spontaneous."),
 ("p", "<b>Example 2.</b> For a reaction ΔH = +30 kJ mol⁻¹ and ΔS = +100 J K⁻¹ mol⁻¹. Above what temperature is it spontaneous? <i>Solution.</i> ΔG = 0 when T = ΔH / ΔS = 30000 / 100 = 300 K, so the reaction is spontaneous above 300 K."),
]

NUCLEAR = [
 ("h", "1. Types of radioactive decay"),
 ("p", "Unstable nuclei change into other nuclei by giving out radiation. In alpha decay the nucleus emits a helium nucleus, so its mass number falls by 4 and its charge number falls by 2, as the equation below shows, where A and Z belong to the original nucleus and A′ and Z′ to the new one. In beta decay an electron or a positron is emitted together with a neutrino. In gamma decay a photon is emitted and the numbers of protons and neutrons do not change."),
 ("eq", "A′ = A − 4,   Z′ = Z − 2"),
 ("p", "In every decay both the mass number and the charge number are conserved. This rule lets us find the missing nucleus in any decay equation."),
 ("h", "2. Mass defect"),
 ("p", "The mass of a nucleus is always a little less than the sum of the masses of its separate protons and neutrons. This difference is called the mass defect Δm, with Z protons, (A − Z) neutrons and nuclear mass M."),
 ("eq", "Δm = Z mₚ + (A − Z) mₙ − M"),
 ("h", "3. Binding energy"),
 ("p", "The mass defect is the mass that was turned into energy when the nucleus formed. The binding energy of a nucleus is the energy needed to pull it apart into separate protons and neutrons, and it equals the mass defect multiplied by the square of the speed of light."),
 ("eq", "E_b = Δm c²"),
 ("p", "In nuclear physics it is convenient to use the atomic mass unit u, where 1 u of mass corresponds to an energy of 931.5 MeV. The binding energy per nucleon tells us how tightly a nucleus is held together."),
 ("h", "4. Worked examples"),
 ("p", "<b>Example 1.</b> Uranium-238 emits an alpha particle. Find the mass number and charge number of the new nucleus. <i>Solution.</i> The mass number is 238 − 4 = 234 and the charge number is 92 − 2 = 90, so the new nucleus is thorium-234."),
 ("p", "<b>Example 2.</b> The mass defect of a nucleus is 0.030 u. Find its binding energy. <i>Solution.</i> E_b = 0.030 × 931.5 ≈ 27.9 MeV."),
]

HEAT_CARNOT = [
 ("h", "1. Heat capacities of a gas"),
 ("p", "More heat is needed to raise the temperature of a gas by one kelvin at constant pressure than at constant volume. At constant pressure the gas expands and does work on its surroundings, so some of the heat leaves as work. For one mole of an ideal gas, the two molar heat capacities differ by the gas constant."),
 ("eq", "Cp − Cv = R"),
 ("p", "The ratio of the two heat capacities is written with the Greek letter gamma and is important for adiabatic processes."),
 ("eq", "γ = Cp / Cv"),
 ("h", "2. First law and adiabatic change"),
 ("p", "In these notes W stands for the work done by the gas, so the heat supplied to a gas is shared between a rise in its internal energy and work done by the gas. For μ moles of an ideal gas, the pressure P, the volume V and the temperature T are related as follows."),
 ("eq", "ΔU = Q − W"),
 ("eq", "PV = μ R T"),
 ("p", "In an adiabatic process no heat enters or leaves, so Q = 0. The gas then does work at the expense of its own internal energy and cools as it expands. For an ideal gas the pressure and volume obey the following relation."),
 ("eq", "P Vᵞ = constant"),
 ("h", "3. Heat engines and the Carnot cycle"),
 ("p", "A heat engine takes heat from a hot reservoir, turns part of it into work and gives the rest to a cold reservoir. The maximum possible efficiency belongs to the ideal Carnot engine working between a hot reservoir at temperature T₁ and a cold reservoir at temperature T₂. Both temperatures must be in kelvin."),
 ("eq", "η = 1 − T₂ / T₁"),
 ("p", "No real engine working between the same two temperatures can have a higher efficiency than this. A larger temperature difference gives a higher efficiency."),
 ("h", "4. Worked examples"),
 ("p", "<b>Example 1.</b> A Carnot engine works between 600 K and 300 K. Find its efficiency. <i>Solution.</i> η = 1 − 300 / 600 = 0.5, or 50%."),
 ("p", "<b>Example 2.</b> Heat of 900 J is supplied to an ideal gas and the gas does 350 J of work. Find the change in its internal energy. <i>Solution.</i> Using the first law, ΔU = Q − W = 900 − 350 = 550 J."),
]

CHAPTERS = [
 ("first_order_kinetics.pdf", "First-Order Reactions: Rate Law and Half-Life", FIRST_ORDER, "Chemistry chapter (demo)"),
 ("rates_and_arrhenius.pdf", "Rate of Reaction, Order and the Arrhenius Equation", ARRHENIUS, "Chemistry chapter (demo)"),
 ("chemistry_first_law_enthalpy.pdf", "Chemical Thermodynamics: Energy, Work and Enthalpy", CHEM_FIRST_LAW, "Chemistry chapter (demo)"),
 ("gibbs_energy_spontaneity.pdf", "Gibbs Energy and Spontaneity", GIBBS, "Chemistry chapter (demo)"),
 ("nuclear_binding_decay_modes.pdf", "Nuclei: Decay Modes and Binding Energy", NUCLEAR, "Physics chapter (demo)"),
 ("heat_capacities_carnot.pdf", "Heat Capacities, Adiabatic Change and the Carnot Engine", HEAT_CARNOT, "Physics chapter (demo)"),
]

if __name__ == "__main__":
    out = ROOT / "data" / "demo_pdfs"
    out.mkdir(parents=True, exist_ok=True)
    for name, title, items, footer in CHAPTERS:
        build(out / name, title, items, footer)
    print("Wrote", [n for n, *_ in CHAPTERS])
