"""Real-time Demo Dashboard stub (Streamlit) for 2027 IEEE AP-S demonstration."""

import streamlit as st


def main() -> None:
    st.set_page_config(page_title="IEEE AP-S 2027 ISAC Monitor", layout="wide")
    st.title("2027 IEEE AP-S ISAC: Wi-Fi Sensing & Reconfigurable Antenna Demo")
    st.info("Skeleton dashboard ready. Connect Rx1/Rx2/Rx3 serial ports in system_config.yaml to stream live CSI.")


if __name__ == "__main__":
    main()
