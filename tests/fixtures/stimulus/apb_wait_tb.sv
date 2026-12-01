// Pair with the exported APB write-with-two-waits stimulus at a 10 ns clock.
module apb_receiver (
  input logic clk, psel, penable, pwrite,
  input logic [15:0] addr,
  input logic [31:0] wdata,
  output wire ready, error,
  output logic [3:0] write_count = 0,
  output logic [15:0] captured_addr,
  output logic [31:0] captured_data
);
  timeunit 1ns;
  timeprecision 1fs;
  logic [1:0] waits = 0;
  assign ready = !(psel && penable) || waits == 2;
  assign error = 1'b0;

  always @(posedge clk) begin
    if (!psel || !penable)
      waits <= 0;
    else if (!ready)
      waits <= waits + 1'b1;
    else if (pwrite) begin
      captured_addr <= addr;
      captured_data <= wdata;
      write_count <= write_count + 1'b1;
    end
  end
endmodule

module tb;
  timeunit 1ns;
  timeprecision 1fs;
  // Use the same first sample and duty cycle in both clock-source runs.
`ifdef TESTBENCH_CLOCK
  bit PCLK;
  initial begin
    #10 PCLK = 1'b1;
    forever #5 PCLK = ~PCLK;
  end
`else
  wire PCLK;
`endif
  wire PSEL, PENABLE, PWRITE, PREADY, PSLVERR, done;
  wire [15:0] PADDR, captured_addr;
  wire [31:0] PWDATA, captured_data;
  wire [3:0] write_count;

  waves_stimulus stimulus (
    .clk(PCLK), .done(done), .drive_PSEL(PSEL), .drive_PENABLE(PENABLE),
    .drive_PWRITE(PWRITE), .drive_PADDR(PADDR), .drive_PWDATA(PWDATA)
  );
  apb_receiver dut (
    .clk(PCLK), .psel(PSEL), .penable(PENABLE), .pwrite(PWRITE),
    .addr(PADDR), .wdata(PWDATA), .ready(PREADY), .error(PSLVERR),
    .write_count(write_count), .captured_addr(captured_addr), .captured_data(captured_data)
  );

  integer edges = 0, wait_edges = 0, accepts = 0;
  always @(posedge PCLK) begin
    edges = edges + 1;
    if ($realtime != edges * 10.0) $fatal(1, "Unexpected clock edge");
    if (edges >= 3 && edges <= 6) begin
      if ({PSEL, PWRITE, PADDR, PWDATA} !== {2'b11, 16'h1000, 32'h2a})
        $fatal(1, "Request changed before completion");
      if (PENABLE !== (edges != 3)) $fatal(1, "Incorrect SETUP / ACCESS timing");
    end else if (PSEL !== 0 || PENABLE !== 0)
      $fatal(1, "Unexpected request outside the transfer");
    if (PSEL && PENABLE) begin
      if (PREADY === 0) begin
        wait_edges = wait_edges + 1;
        if (edges != 4 && edges != 5) $fatal(1, "Unexpected wait");
        $display("WAIT   %0d ns", $time);
      end else if (PREADY === 1 && PSLVERR === 0) begin
        accepts = accepts + 1;
        if (edges != 6) $fatal(1, "Unexpected completion edge");
        $display("ACCEPT %0d ns addr=0x%h data=0x%h", $time, PADDR, PWDATA);
      end else $fatal(1, "Invalid peripheral response");
    end
  end
  initial begin
    $dumpfile("apb-handshake.vcd");
    $dumpvars(1, tb);
    wait (done === 1'b1);
    if (edges != 10 || wait_edges != 2 || accepts != 1 || write_count !== 1 ||
        captured_addr !== 16'h1000 || captured_data !== 32'h2a)
      $fatal(1, "Receiver or scoreboard mismatch");
    $display("PASS   %0d clock edges, %0d waits, %0d write", edges, wait_edges, accepts);
    $finish;
  end
  initial #200 $fatal(1, "Stimulus never finished");
endmodule
