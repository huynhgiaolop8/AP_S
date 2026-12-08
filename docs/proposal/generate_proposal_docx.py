"""Generate a formatted .docx Word file (12pt Times New Roman, 4-page limit) for IEEE AP-S 2027."""

from pathlib import Path
from docx import Document  # type: ignore
from docx.enum.text import WD_ALIGN_PARAGRAPH  # type: ignore
from docx.shared import Inches, Pt, RGBColor  # type: ignore


def build_proposal_docx(output_path: Path) -> None:
    doc = Document()

    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(12)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_t = title.add_run(
        "Reconfigurable Polarization and Beam-Steering Receiving Antenna System for Wi-Fi ISAC"
    )
    run_t.bold = True
    run_t.font.name = "Times New Roman"
    run_t.font.size = Pt(14)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_s = sub.add_run(
        "2027 IEEE AP-S Student Design Contest - Preliminary Proposal\n"
        "Team: [University / Team Name] | Members: [Student 1, Student 2, Student 3] | "
        "Mentor: [Name, IEEE AP-S Member #XXXXXX]"
    )
    run_s.font.name = "Times New Roman"
    run_s.font.size = Pt(11)
    run_s.font.color.rgb = RGBColor(80, 80, 80)

    def add_heading_12pt(text: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(text)
        r.bold = True
        r.font.name = "Times New Roman"
        r.font.size = Pt(12)

    def add_body(text: str) -> None:
        p = doc.add_paragraph(text)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(6)

    def add_placeholder(text: str) -> None:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.italic = True
        r.font.color.rgb = RGBColor(90, 90, 90)

    add_heading_12pt("1. System Description")
    add_body(
        "This project designs a 2.4 GHz reconfigurable receiving antenna system for Integrated "
        "Sensing and Communications (ISAC) using unmodified commercial off-the-shelf (COTS) Wi-Fi "
        "transmitters. To comply with local radio regulations for the Kyoto demonstration, all "
        "student-built hardware operates strictly as a passive receiver. No RF transmission occurs "
        "through the custom antenna array."
    )
    add_body(
        "Each receiver node uses a three-element horizontal array operating in the 2.40 to 2.48 GHz "
        "ISM band. Placing the elements horizontally in the azimuth plane allows the main beam to "
        "steer across a room floor plan and place pattern nulls toward interfering sources, which a "
        "vertical stack cannot do in azimuth. Switching is handled by a low-loss SP4T RF switch "
        "(PE42440 or SKY13414-485LF) paired with PIN diodes (BAR64-02V or SMP1345-079LF) for "
        "polarization agility between horizontal and vertical states. DC-blocking capacitors "
        "(100 pF, C0G) isolate the ESP32 RF port and antenna feeds from control voltages, while "
        "33 nH RF chokes isolate GPIO bias lines from the 2.4 GHz signal path. Initial prototypes "
        "will be fabricated on FR4 for vector network analyzer tuning, followed by final fabrication "
        "on Rogers RO4003C to reduce dielectric loss."
    )
    add_placeholder(
        "[Insert Figure 1: Simulated S11, azimuth beam-steering patterns, and pattern null depth "
        "from Ansys HFSS / CST Studio Suite across the 6 switch states.]"
    )
    add_body(
        "Each antenna array connects via a short 50-ohm U.FL-to-SMA coaxial cable (5 to 15 cm) to "
        "an ESP32-S3-WROOM-1U-N16R8 microcontroller (16 MB Flash, 8 MB Octal PSRAM). The firmware "
        "runs on Espressif ESP-IDF in promiscuous receive-only mode (esp_wifi_set_promiscuous and "
        "esp_wifi_set_csi) at a fixed 20 MHz bandwidth (WIFI_BW20) with Wi-Fi power saving disabled "
        "and no router association. GPIOs 4, 5, and 6 drive the RF switch and PIN diode bias "
        "network, avoiding the N16R8 Octal PSRAM pins (GPIO 33-37) and native USB pins (GPIO 19-20)."
    )
    add_body(
        "Because the ESP32-S3 has a single RF receive chain, each node alternates between Sensing "
        "and Communication in a fast time-multiplexed cycle. During a 900 ms Sensing slot, the node "
        "sweeps through 6 antenna states (150 ms per state), parses Legacy Long Training Field "
        "(LLTF) IQ subcarriers, and tracks human-band motion relative to an adaptive room baseline. "
        "During the subsequent 200 ms Communication slot, the node locks its GPIO state to the "
        "configuration that achieved the highest signal-to-noise ratio (SNR) for the target transmitter."
    )

    add_heading_12pt("2. Demonstration Setup and Signal Processing")
    add_body(
        "The testbed models a multi-table meeting room with one unmodified COTS Wi-Fi router placed "
        "near the center on Channel 1 as the primary illuminator and data source. Three ESP32-S3 "
        "receiver nodes are positioned at three corners of the main room (top-right, bottom-right, "
        "and bottom-left) to cover distinct Fresnel zones around the seating areas without placing "
        "sensors inside an adjacent restricted room. When demonstrating interference suppression in "
        "Communication mode, a second unmodified COTS transmitter (a mobile hotspot or secondary "
        "router) is placed at an angular offset on the same channel."
    )
    add_placeholder(
        "[Insert Figure 2: Floor plan of the 1-Tx, 3-Rx room deployment showing coverage zones "
        "and Cat6 RS485 wiring.]"
    )
    add_body(
        "To avoid wireless self-interference and comply with receive-only rules, the three receiver "
        "nodes do not transmit data over Wi-Fi. Instead, they share a wired half-duplex RS485 bus "
        "over a single twisted pair inside a Cat6 cable (115200 bps) wired to a USB-to-RS485 adapter "
        "on a team-owned host laptop. The laptop acts as the RS485 master, polling each node "
        "sequentially (@POLL,1 to @POLL,3) and verifying an 8-bit XOR checksum on every $DATA reply frame."
    )
    add_body(
        "Measurements and post-processing are divided across two domains. On the RF hardware side, "
        "we measure return loss (S11) on a VNA and 2D azimuth radiation patterns in an anechoic "
        "chamber to verify main-beam gain, polarization isolation, and pattern null depth across all "
        "six switch states. On the ISAC backend side, each ESP32-S3 computes subcarrier amplitudes, "
        "filters out edge guard subcarriers, and outputs a compact motion score, best antenna state, "
        "average RSSI, SNR (rssi minus noise floor), and Packet Reception Ratio (PRR). The Python "
        "host pipeline applies Hampel outlier removal and a 0.2 to 5 Hz Butterworth bandpass filter "
        "for offline analysis, and fuses the three corners using an OR rule with a 2.5-second "
        "temporal persistence window and 15-second empty-hold hysteresis so single-corner occupants "
        "are not missed. A separate network interface on the laptop can optionally forward room "
        "occupancy states to a smart lighting controller."
    )

    add_heading_12pt("3. Bill of Materials (BOM)")
    add_body(
        "The table below lists estimated component costs in USD for three active receiver nodes, "
        "one spare node, antenna PCBs, and COTS transmitters. Team-owned laptops used for host "
        "logging and real-time visualization, as well as university VNA and chamber facilities, "
        "are excluded from the $1,500 hardware budget."
    )

    rows = [
        ("Item / Part Description", "Qty", "Unit Est. (USD)", "Total (USD)"),
        ("ESP32-S3-WROOM-1U-N16R8 DevKit (U.FL port, 3 active + 1 spare)", "4", "$12.00", "$48.00"),
        ("SP4T RF Switch IC (PE42440 or SKY13414-485LF)", "12", "$3.50", "$42.00"),
        ("RF PIN Diodes (BAR64-02V or SMP1345-079LF)", "40", "$0.80", "$32.00"),
        ("Bias-tee passive kit (RF chokes, C0G DC-block caps, resistors)", "1 lot", "$35.00", "$35.00"),
        ("50-ohm SMA edge-launch connectors and U.FL-to-SMA coax cables", "12", "$4.50", "$54.00"),
        ("Power supplies / Li-ion 18650 packs and USB-C cables", "4", "$12.00", "$48.00"),
        ("UART-to-RS485 modules, USB-to-RS485 adapter, and Cat6 cable", "1 lot", "$40.00", "$40.00"),
        ("Antenna PCB fabrication - Batch 1 (FR4 prototype)", "1 lot", "$60.00", "$60.00"),
        ("Antenna PCB fabrication - Batch 2 (Rogers RO4003C, 4-6 boards)", "1 lot", "$280.00", "$280.00"),
        ("Non-metallic antenna mounts (3D-printed PLA / acrylic, nylon screws)", "1 lot", "$45.00", "$45.00"),
        ("Unmodified COTS Wi-Fi Router (primary Tx + optional interferer)", "2", "$45.00", "$90.00"),
        ("Smart room demo load (Wi-Fi smart bulbs / plugs)", "2", "$15.00", "$30.00"),
        ("RF test accessories (50-ohm SMA load, fixed 10/20 dB attenuators)", "1 lot", "$80.00", "$80.00"),
        ("International component shipping and contingency (~15%)", "1 lot", "$150.00", "$150.00"),
        ("Total Estimated System Cost (Contest Limit: $1,500.00)", "-", "-", "$1,034.00"),
    ]

    table = doc.add_table(rows=len(rows), cols=4)
    table.style = "Table Grid"
    for r_idx, row_data in enumerate(rows):
        row_cells = table.rows[r_idx].cells
        for c_idx, val in enumerate(row_data):
            p = row_cells[c_idx].paragraphs[0]
            run = p.add_run(val)
            run.font.name = "Times New Roman"
            run.font.size = Pt(10)
            if r_idx == 0 or r_idx == len(rows) - 1:
                run.bold = True

    add_heading_12pt("4. Mentor Support Letter")
    add_body(
        "A signed letter from our professional mentor ([Mentor Name], IEEE AP-S Member) is "
        "attached confirming supervision of the project and verifying that the student team members "
        "are primarily responsible for designing, fabricating, programming, and testing the system."
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    print(f"Saved Word proposal to: {output_path}")


if __name__ == "__main__":
    build_proposal_docx(Path("docs/proposal/IEEE_APS_2027_Proposal.docx"))
