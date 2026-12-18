# Export every function's address ranges to CSV for `ledger.py --ranges` (EZCOV for Cartographer).
# Run from Ghidra's Script Manager on the open program, or headless (see ledger README).
# Appends to the CSV, so one file can hold several programs. Not tested against your Ghidra build.
# @category Ledger
# @runtime PyGhidra
import csv
import os

args = getScriptArgs()
out = args[0] if args else os.path.join(os.path.expanduser("~"), "ledger_ranges.csv")
program = currentProgram.getDomainFile().getName()      # e.g. acmed-1a2b3c (pyghidra-mcp naming: file-sha1[:6])
imagebase = currentProgram.getImageBase().getOffset()
new = not os.path.exists(out)
n = 0
with open(out, "a", newline="") as fh:
    w = csv.writer(fh)
    if new:
        w.writerow(["program", "function", "entry", "start", "size", "imagebase"])
    for f in currentProgram.getFunctionManager().getFunctions(True):
        entry = f.getEntryPoint().getOffset()
        for r in f.getBody():
            w.writerow([program, f.getName(), hex(entry), hex(r.getMinAddress().getOffset()),
                        int(r.getLength()), hex(imagebase)])
            n += 1
print("ExportFunctionRanges: wrote %d ranges for %s to %s" % (n, program, out))
