// =============================================================================
//  voice_morse_pl_top.v
//  PYNQ-Z2  Programmable Logic (PL) Top Level
//
//  Responsibilities:
//    1. Receive morse data from PS via AXI-Lite registers
//    2. Drive an I2C LCD (HD44780 + PCF8574 I2C backpack) on PmodB
//       SCL → JB1_P  (W14)
//       SDA → JB1_N  (Y14)
//    3. Optional: blink onboard LED (dot=short, dash=long) for visual output
//
//  AXI Register Map (32-bit word aligned):
//    0x00  MORSE_DATA  [7:0]=packed symbols [25:24]=reserved [31:24]=ASCII char
//    0x04  MORSE_LEN   [4:0]=number of symbols (0..5 typically)
//    0x08  CHAR_READY  [0]=1 triggers processing (PS writes 1 then 0)
//    0x0C  STATUS      [0]=busy  [1]=lcd_ready
//
//  Clock: 125 MHz from Ethernet PHY (H16)
// =============================================================================

`timescale 1ns / 1ps

module voice_morse_pl_top #(
    parameter CLK_HZ     = 125_000_000,
    parameter I2C_KHZ    = 100,
    parameter LCD_ADDR   = 7'h27        // PCF8574 default I2C address
)(
    input  wire        clk,             // 125 MHz  (H16)
    input  wire        reset_sw,        // SW0 (M20) active-high reset

    // PmodB I2C LCD (HD44780 + PCF8574)
    output wire        i2c_scl,         // JB1_P  W14
    inout  wire        i2c_sda,         // JB1_N  Y14

    // Status LEDs
    output wire        led_dot,         // R14 LED0 – dot indicator
    output wire        led_dash,        // P14 LED1 – dash indicator

    // AXI-Lite slave interface (connected to PS via Vivado block design)
    // -- write address channel
    input  wire [31:0] s_axi_awaddr,
    input  wire        s_axi_awvalid,
    output wire        s_axi_awready,
    // -- write data channel
    input  wire [31:0] s_axi_wdata,
    input  wire [ 3:0] s_axi_wstrb,
    input  wire        s_axi_wvalid,
    output wire        s_axi_wready,
    // -- write response channel
    output wire [ 1:0] s_axi_bresp,
    output wire        s_axi_bvalid,
    input  wire        s_axi_bready,
    // -- read address channel
    input  wire [31:0] s_axi_araddr,
    input  wire        s_axi_arvalid,
    output wire        s_axi_arready,
    // -- read data channel
    output wire [31:0] s_axi_rdata,
    output wire [ 1:0] s_axi_rresp,
    output wire        s_axi_rvalid,
    input  wire        s_axi_rready
);

// ─────────────────────────────────────────────────────────────────────────────
//  AXI-Lite register file
// ─────────────────────────────────────────────────────────────────────────────
reg [31:0] reg_morse_data  = 0;
reg [31:0] reg_morse_len   = 0;
reg [31:0] reg_char_ready  = 0;
reg [31:0] reg_status      = 0;

reg        aw_active = 0;
reg [31:0] aw_addr   = 0;

// Write path
assign s_axi_awready = ~aw_active;
assign s_axi_wready  = aw_active;
assign s_axi_bresp   = 2'b00;
assign s_axi_bvalid  = aw_active & s_axi_wvalid;

always @(posedge clk) begin
    if (reset_sw) begin
        aw_active <= 0;
    end else begin
        if (s_axi_awvalid && s_axi_awready) begin
            aw_active <= 1;
            aw_addr   <= s_axi_awaddr;
        end
        if (s_axi_wvalid && s_axi_wready) begin
            aw_active <= 0;
            case (aw_addr[3:2])
                2'd0: reg_morse_data  <= s_axi_wdata;
                2'd1: reg_morse_len   <= s_axi_wdata;
                2'd2: reg_char_ready  <= s_axi_wdata;
                // STATUS is read-only
            endcase
        end
    end
end

// Read path
reg        ar_valid_r = 0;
reg [31:0] ar_data_r  = 0;

assign s_axi_arready = ~ar_valid_r;
assign s_axi_rvalid  = ar_valid_r;
assign s_axi_rdata   = ar_data_r;
assign s_axi_rresp   = 2'b00;

always @(posedge clk) begin
    if (reset_sw) begin
        ar_valid_r <= 0;
    end else begin
        if (s_axi_arvalid && s_axi_arready) begin
            ar_valid_r <= 1;
            case (s_axi_araddr[3:2])
                2'd0: ar_data_r <= reg_morse_data;
                2'd1: ar_data_r <= reg_morse_len;
                2'd2: ar_data_r <= reg_char_ready;
                2'd3: ar_data_r <= reg_status;
                default: ar_data_r <= 32'hDEADBEEF;
            endcase
        end
        if (s_axi_rvalid && s_axi_rready)
            ar_valid_r <= 0;
    end
end

// ─────────────────────────────────────────────────────────────────────────────
//  Edge detect on CHAR_READY[0]
// ─────────────────────────────────────────────────────────────────────────────
reg char_ready_prev = 0;
wire char_ready_pulse;

always @(posedge clk) char_ready_prev <= reg_char_ready[0];
assign char_ready_pulse = reg_char_ready[0] & ~char_ready_prev;

// ─────────────────────────────────────────────────────────────────────────────
//  Morse player – drives LED and feeds LCD controller
// ─────────────────────────────────────────────────────────────────────────────
// Timing: dot = 100ms, dash = 300ms, symbol gap = 100ms, char gap = 300ms
localparam DOT_TICKS  = CLK_HZ / 10;        // 100 ms
localparam DASH_TICKS = CLK_HZ * 3 / 10;   // 300 ms
localparam GAP_TICKS  = CLK_HZ / 10;        // 100 ms  (inter-symbol)
localparam CGAP_TICKS = CLK_HZ * 3 / 10;   // 300 ms  (inter-char)
localparam WGAP_TICKS = CLK_HZ * 7 / 10;   // 700 ms  (word gap)

reg [4:0]  morse_sym_count = 0;
reg [25:0] morse_bits      = 0;
reg [7:0]  morse_ascii     = 0;
reg [4:0]  sym_idx         = 0;

reg [27:0] timer      = 0;
reg        led_dot_r  = 0;
reg        led_dash_r = 0;

// LCD write trigger from Morse player
reg        lcd_wr_en    = 0;
reg [7:0]  lcd_char_out = 0;
wire       lcd_busy;

// Morse FSM
localparam M_IDLE        = 3'd0;
localparam M_LOAD        = 3'd1;
localparam M_PLAY_ON     = 3'd2;
localparam M_PLAY_OFF    = 3'd3;
localparam M_CHAR_GAP    = 3'd4;
localparam M_WORD_GAP    = 3'd5;
localparam M_LCD_WAIT    = 3'd6;

reg [2:0] m_state = M_IDLE;
reg       pl_busy = 0;

always @(posedge clk) begin
    if (reset_sw) begin
        m_state      <= M_IDLE;
        pl_busy      <= 0;
        led_dot_r    <= 0;
        led_dash_r   <= 0;
        lcd_wr_en    <= 0;
    end else begin
        lcd_wr_en <= 0;  // pulse only

        case (m_state)
            M_IDLE: begin
                pl_busy <= 0;
                if (char_ready_pulse) begin
                    pl_busy        <= 1;
                    morse_bits      <= reg_morse_data[25:0];
                    morse_sym_count <= reg_morse_len[4:0];
                    morse_ascii     <= reg_morse_data[31:24];
                    sym_idx         <= 0;
                    m_state         <= M_LOAD;
                end
            end

            M_LOAD: begin
                if (morse_sym_count == 0) begin
                    // Word gap
                    timer   <= WGAP_TICKS;
                    m_state <= M_WORD_GAP;
                end else begin
                    // Decide dot or dash for current symbol
                    if (morse_bits[sym_idx] == 0) begin
                        timer      <= DOT_TICKS;
                        led_dot_r  <= 1;
                        led_dash_r <= 0;
                    end else begin
                        timer      <= DASH_TICKS;
                        led_dot_r  <= 0;
                        led_dash_r <= 1;
                    end
                    m_state <= M_PLAY_ON;
                end
            end

            M_PLAY_ON: begin
                if (timer > 0)
                    timer <= timer - 1;
                else begin
                    led_dot_r  <= 0;
                    led_dash_r <= 0;
                    timer      <= GAP_TICKS;
                    sym_idx    <= sym_idx + 1;
                    m_state    <= M_PLAY_OFF;
                end
            end

            M_PLAY_OFF: begin
                if (timer > 0)
                    timer <= timer - 1;
                else begin
                    if (sym_idx >= morse_sym_count) begin
                        // All symbols done – write ASCII char to LCD
                        if (!lcd_busy) begin
                            lcd_char_out <= morse_ascii;
                            lcd_wr_en    <= 1;
                            m_state      <= M_LCD_WAIT;
                        end
                    end else begin
                        m_state <= M_LOAD; // next symbol
                    end
                end
            end

            M_CHAR_GAP: begin
                if (timer > 0)
                    timer <= timer - 1;
                else
                    m_state <= M_IDLE;
            end

            M_WORD_GAP: begin
                if (timer > 0)
                    timer <= timer - 1;
                else begin
                    // Write space to LCD
                    if (!lcd_busy) begin
                        lcd_char_out <= 8'h20;  // ASCII space
                        lcd_wr_en    <= 1;
                        m_state      <= M_LCD_WAIT;
                    end
                end
            end

            M_LCD_WAIT: begin
                if (!lcd_busy) begin
                    timer   <= CGAP_TICKS;
                    m_state <= M_CHAR_GAP;
                end
            end
        endcase
    end
end

assign led_dot  = led_dot_r;
assign led_dash = led_dash_r;

// Update STATUS register
always @(posedge clk)
    reg_status <= {30'd0, lcd_ready_flag, pl_busy};

// ─────────────────────────────────────────────────────────────────────────────
//  I2C LCD Controller (HD44780 via PCF8574 expander)
// ─────────────────────────────────────────────────────────────────────────────
wire lcd_ready_flag;

i2c_lcd_ctrl #(
    .CLK_HZ   (CLK_HZ),
    .I2C_KHZ  (I2C_KHZ),
    .LCD_ADDR (LCD_ADDR)
) lcd_inst (
    .clk       (clk),
    .reset     (reset_sw),
    .char_in   (lcd_char_out),
    .wr_en     (lcd_wr_en),
    .busy      (lcd_busy),
    .ready     (lcd_ready_flag),
    .i2c_scl   (i2c_scl),
    .i2c_sda   (i2c_sda)
);

endmodule
