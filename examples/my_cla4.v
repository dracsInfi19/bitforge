// 4-bit carry-lookahead adder
module cla4 (a, b, cin, s, cout);
  input [3:0] a, b;
  input cin;
  output [3:0] s;
  output cout;
  wire [3:0] p, g;
  wire c1, c2, c3;
  assign p[0] = a[0] ^ b[0];  assign g[0] = a[0] & b[0];
  assign p[1] = a[1] ^ b[1];  assign g[1] = a[1] & b[1];
  assign p[2] = a[2] ^ b[2];  assign g[2] = a[2] & b[2];
  assign p[3] = a[3] ^ b[3];  assign g[3] = a[3] & b[3];
  assign c1 = g[0] | (p[0] & cin);
  assign c2 = g[1] | (p[1] & g[0]) | (p[1] & p[0] & cin);
  assign c3 = g[2] | (p[2] & g[1]) | (p[2] & p[1] & g[0]) | (p[2] & p[1] & p[0] & cin);
  assign cout = g[3] | (p[3] & g[2]) | (p[3] & p[2] & g[1]) | (p[3] & p[2] & p[1] & g[0]) | (p[3] & p[2] & p[1] & p[0] & cin);
  assign s[0] = p[0] ^ cin;
  assign s[1] = p[1] ^ c1;
  assign s[2] = p[2] ^ c2;
  assign s[3] = p[3] ^ c3;
endmodule