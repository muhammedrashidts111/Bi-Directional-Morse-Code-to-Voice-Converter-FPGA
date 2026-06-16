# =============================================================================
# pynq_z2.xdc  —  Voice-to-Morse PYNQ-Z2
# =============================================================================
# Physical pin constraints for the 4 output signals only.
# Port names MUST match the BD port names created in create_project.tcl:
#   LD0    -> bd port LD0    (xlslice of gpio_io_o[0])
#   LD1    -> bd port LD1    (xlslice of gpio_io_o[1])
#   LD2    -> bd port LD2    (xlslice of gpio_io_o[2])
#   BUZZER -> bd port BUZZER (xlslice of gpio2_io_o[0])
#
# All GPIO bus signals (gpio_io_o[31:0], gpio_io_i, gpio_io_t, gpio2_io_o)
# are INTERNAL to the block design. Only these 4 single-bit ports exist
# at the top level. This keeps the design well within the 125 user-IO limit.
#
# PYNQ-Z2 schematic references:
#   LD0  = R14   (onboard green LED 0)
#   LD1  = P14   (onboard green LED 1)
#   LD2  = N16   (onboard green LED 2)
#   BUZZER = E15 (PMOD JA pin 1 — wire your buzzer here)
#                 Alternatives: N15 (JA[0]), L14 (JA[1]) etc.
# =============================================================================

# -----------------------------------------------------------------------------
# LED 0  —  LD0  (R14)
# -----------------------------------------------------------------------------
set_property PACKAGE_PIN R14 [get_ports LD0]
set_property IOSTANDARD  LVCMOS33 [get_ports LD0]

# -----------------------------------------------------------------------------
# LED 1  —  LD1  (P14)
# -----------------------------------------------------------------------------
set_property PACKAGE_PIN P14 [get_ports LD1]
set_property IOSTANDARD  LVCMOS33 [get_ports LD1]

# -----------------------------------------------------------------------------
# LED 2  —  LD2  (N16)
# -----------------------------------------------------------------------------
set_property PACKAGE_PIN N16 [get_ports LD2]
set_property IOSTANDARD  LVCMOS33 [get_ports LD2]

# -----------------------------------------------------------------------------
# Buzzer  —  PMOD JA pin 1  (E15)
# Change to whichever pin your buzzer is physically wired to.
# Common PMOD JA options:
#   JA[0] = N15    JA[1] = L14    JA[2] = K16    JA[3] = K14
#   JA[4] = N15    JA[5] = L14    JA[6] = K16    JA[7] = K14
# -----------------------------------------------------------------------------
set_property PACKAGE_PIN E15 [get_ports BUZZER]
set_property IOSTANDARD  LVCMOS33 [get_ports BUZZER]

# -----------------------------------------------------------------------------
# Output drive / slew  (optional but good practice for clean signals)
# -----------------------------------------------------------------------------
set_property DRIVE      8    [get_ports {LD0 LD1 LD2 BUZZER}]
set_property SLEW       SLOW [get_ports {LD0 LD1 LD2 BUZZER}]

# -----------------------------------------------------------------------------
# Timing: these are purely PS-software driven, no setup/hold constraints needed
# -----------------------------------------------------------------------------
set_false_path -to [get_ports {LD0 LD1 LD2 BUZZER}]
