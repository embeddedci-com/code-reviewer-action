// E2E test fixture for the AI reviewer: DAC start/period handoff between two clocks.
module dac_ctrl (
    input  wire        clk24,
    input  wire        clk48,
    input  wire        rst,
    // clk24 domain: host writes a new period and pulses start
    input  wire [15:0] period_in,
    input  wire        start_in,
    // clk48 domain: waveform engine
    output reg  [15:0] period_out,
    output reg         running
);
    // clk24 side: hold the requested period
    reg [15:0] period_req;
    reg        start_toggle;
    always @(posedge clk24) begin
        if (rst) begin
            period_req   <= 16'd0;
            start_toggle <= 1'b0;
        end else if (start_in) begin
            period_req   <= period_in;
            start_toggle <= ~start_toggle;
        end
    end

    // clk48 side: synchronize the toggle, then take the period
    reg [2:0] tog_sync;
    reg [15:0] counter;
    wire start48 = tog_sync[2] ^ tog_sync[1];
    always @(posedge clk48) begin
        tog_sync <= {tog_sync[1:0], start_toggle};
        if (start48) begin
            period_out <= period_req;
            running    <= 1'b1;
            counter    <= period_out;
        end else if (running) begin
            if (counter == 0)
                counter <= period_out;
            else
                counter <= counter - 1'b1;
        end
    end
endmodule
