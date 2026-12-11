"""Builds the two demo chapters in data/demo_pdfs/ (needs: pip install reportlab).
You do NOT need to run this: the PDFs are already included. It is here so they can be regenerated or edited.
Both chapters are written from scratch (no copyrighted text)."""
import os
from pathlib import Path
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def register_fonts():
    windows_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    font_sets = [
        (Path("C:/Windows/Fonts"), ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf")),
        (windows_fonts, ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf")),
        (Path("C:/Windows/Fonts"), ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
        (windows_fonts, ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
        (Path("/usr/share/fonts/truetype/dejavu"), (
            "DejaVuSans.ttf", "DejaVuSans-Bold.ttf",
            "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf",
        )),
        (Path("/System/Library/Fonts/Supplemental"), (
            "Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf",
        )),
        (Path("/Library/Fonts"), (
            "Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf",
        )),
    ]

    for directory, filenames in font_sets:
        paths = [directory / filename for filename in filenames]
        if all(path.is_file() for path in paths):
            for name, path in zip(("Body", "Bold", "Ital", "BoldItal"), paths):
                pdfmetrics.registerFont(TTFont(name, str(path)))
            pdfmetrics.registerFontFamily(
                "Body", normal="Body", bold="Bold", italic="Ital", boldItalic="BoldItal"
            )
            return "Body", "Bold", "Ital"

    pdfmetrics.registerFontFamily(
        "Helvetica", normal="Helvetica", bold="Helvetica-Bold",
        italic="Helvetica-Oblique", boldItalic="Helvetica-BoldOblique",
    )
    return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"


BODY_FONT, BOLD_FONT, ITALIC_FONT = register_fonts()

TITLE = ParagraphStyle("t", fontName=BOLD_FONT, fontSize=20, leading=26, spaceAfter=14, textColor="#1d3b2a")
H = ParagraphStyle("h", fontName=BOLD_FONT, fontSize=13.5, leading=18, spaceBefore=12, spaceAfter=7, textColor="#1d3b2a")
P = ParagraphStyle("p", fontName=BODY_FONT, fontSize=10.5, leading=15.5, spaceAfter=9, alignment=TA_JUSTIFY)
EQ = ParagraphStyle("eq", fontName=ITALIC_FONT, fontSize=12, leading=16, alignment=TA_CENTER, spaceBefore=6, spaceAfter=12)


def build(path, title, items, footer):
    def foot(c, d):
        c.setFont(BODY_FONT, 8); c.setFillGray(0.45)
        c.drawCentredString(A4[0] / 2, 12 * mm, f"{footer}  |  page {d.page}")
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=25 * mm, rightMargin=25 * mm, topMargin=22 * mm, bottomMargin=24 * mm, title=title)
    flow = [Paragraph(title, TITLE)]
    for kind, text in items:
        flow.append(Paragraph(text, {"h": H, "p": P, "eq": EQ}[kind]))
    doc.build(flow, onFirstPage=foot, onLaterPages=foot)


RADIO = [
 ("h", "1. What is radioactivity?"),
 ("p", "Some nuclei are unstable. Left alone, they change into other nuclei by giving out an alpha particle, a beta particle or gamma radiation. This process is called radioactive decay. It starts by itself, and heating, cooling or squeezing the sample does not change how fast it happens."),
 ("p", "We can never say when one particular nucleus will decay. In a large sample, however, the behaviour is very regular: the number of nuclei that decay each second is proportional to the number of undecayed nuclei still present."),
 ("eq", "dN/dt = −λN"),
 ("p", "Here N is the number of undecayed nuclei at time t, and λ is the decay constant. Its value depends only on the kind of nucleus, and its unit is s⁻¹."),
 ("h", "2. The decay law"),
 ("p", "Integrating the relation above, and writing N₀ for the number of nuclei at t = 0, gives the decay law. The number of undecayed nuclei falls exponentially with time."),
 ("eq", "N = N₀ e^(−λt)"),
 ("p", "Taking natural logarithms, the time needed for the sample to fall from N₀ to N can be written as follows."),
 ("eq", "t = (1/λ) ln(N₀/N)"),
 ("h", "3. Half-life and mean life"),
 ("p", "The half-life T½ is the time in which the number of undecayed nuclei falls to half of its starting value. Putting N = N₀/2 in the decay law gives a simple link between T½ and λ."),
 ("eq", "T½ = ln 2 / λ = 0.693 / λ"),
 ("p", "A key point is that the half-life does not depend on how many nuclei we start with. After every half-life the number is halved again, so after n half-lives the number left is as follows."),
 ("eq", "N = N₀ / 2ⁿ"),
 ("p", "The mean life τ is the average time for which a nucleus survives before it decays. It is the reciprocal of the decay constant."),
 ("eq", "τ = 1/λ = T½ / 0.693"),
 ("h", "4. Activity"),
 ("p", "The activity R of a sample is the number of decays per second. Its SI unit is the becquerel (Bq), where 1 Bq is one decay per second. The activity is proportional to the number of undecayed nuclei."),
 ("eq", "R = −dN/dt = λN"),
 ("p", "Because N falls exponentially, the activity falls in the same way, and R₀ is the activity at t = 0."),
 ("eq", "R = R₀ e^(−λt)"),
 ("h", "5. Worked examples"),
 ("p", "<b>Example 1.</b> A radioactive sample has a half-life of 6 hours. What fraction of the sample is left after 18 hours? <i>Solution.</i> The time 18 h is 18/6 = 3 half-lives, so the fraction left is (1/2)³ = 1/8."),
 ("p", "<b>Example 2.</b> A sample has an activity of 4000 Bq and a decay constant of 2.0 × 10⁻³ s⁻¹. How many undecayed nuclei does it contain? <i>Solution.</i> Since R = λN, we get N = R/λ = 4000 / (2.0 × 10⁻³) = 2.0 × 10⁶ nuclei."),
 ("h", "6. Extension: decay chains and alpha-decay theory"),
 ("p", "When a nucleus decays into another radioactive nucleus, which then decays in turn, the numbers of nuclei at every stage obey a set of coupled differential equations known as the Bateman equations. Solving them for a long chain needs advanced mathematics, and this is not required at the level of this chapter."),
 ("p", "The wide range of alpha-decay half-lives, from fractions of a microsecond to billions of years, is explained by Gamow's theory, in which the alpha particle tunnels through the energy barrier of the nucleus. The calculation uses quantum mechanics and goes beyond this course."),
]

THERMO = [
 ("h", "1. Internal energy, heat and work"),
 ("p", "The internal energy U of a gas is the total energy of its molecules. It depends only on the state of the gas, not on how the gas reached that state. For an ideal gas, U depends only on the temperature."),
 ("p", "Heat Q is energy that flows because of a temperature difference. Work W is energy transferred when the gas pushes on its surroundings, for example by expanding against a piston."),
 ("h", "2. The first law of thermodynamics"),
 ("p", "The heat supplied to a system is used partly to increase its internal energy and partly to do work on the surroundings. In these notes, W stands for the work done by the system, so W is positive when the gas expands and Q is positive when heat flows into the gas."),
 ("eq", "ΔU = Q − W"),
 ("h", "3. Work done by a gas"),
 ("p", "When a gas expands against a constant pressure P, and its volume changes by ΔV, the work done by the gas is given by the expression below."),
 ("eq", "W = P ΔV"),
 ("p", "The amount of gas is measured in moles and written with the symbol μ. For an ideal gas, the pressure, volume and temperature are related as follows, where R is the universal gas constant."),
 ("eq", "PV = μ R T"),
 ("h", "4. Isothermal and adiabatic processes"),
 ("p", "In an isothermal process the temperature stays constant, so the internal energy of an ideal gas does not change. All the heat taken in is converted to work, and for μ moles expanding from V₁ to V₂ the work is as follows."),
 ("eq", "W = μ R T ln(V₂/V₁)"),
 ("p", "In an adiabatic process no heat enters or leaves the gas, so Q = 0. The first law then says that the gas does work at the expense of its own internal energy."),
 ("eq", "ΔU = −W"),
 ("h", "5. Heat capacities"),
 ("p", "The molar heat capacities at constant pressure and at constant volume are written Cp and Cv. For an ideal gas they differ by the gas constant."),
 ("eq", "Cp − Cv = R"),
 ("h", "6. Worked examples"),
 ("p", "<b>Example 1.</b> A gas absorbs 500 J of heat and expands, doing 200 J of work on its surroundings. Find the change in its internal energy. <i>Solution.</i> Using the first law, ΔU = Q − W = 500 − 200 = 300 J."),
 ("p", "<b>Example 2.</b> Two moles of an ideal gas expand isothermally at 300 K from 1 L to 2 L. Find the work done by the gas (R = 8.31 J mol⁻¹ K⁻¹). <i>Solution.</i> W = μRT ln(V₂/V₁) = 2 × 8.31 × 300 × 0.693 ≈ 3.46 × 10³ J."),
 ("h", "7. Extension: the statistical meaning of entropy"),
 ("p", "Boltzmann showed that the entropy S of a system is related to the number of microscopic arrangements Ω that correspond to the same overall state. A system tends towards the state with the largest number of arrangements. This statistical treatment is not part of the present syllabus."),
]

if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "data" / "demo_pdfs"
    out.mkdir(parents=True, exist_ok=True)
    build(out / "radioactivity.pdf", "Radioactivity and the Decay Law", RADIO, "Physics chapter (demo)")
    build(out / "thermodynamics_first_law_reference.pdf", "Thermodynamics: The First Law (Reference Notes)", THERMO, "Reference notes (demo)")
    print("Wrote", [p.name for p in out.glob("*.pdf")])
