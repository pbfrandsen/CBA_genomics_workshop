#!/usr/bin/env python3
"""Prepare an assembly for a fast BLAST search for BlobTools.

Each contig is cut into 100 kb chunks and up to 10 evenly spaced chunks are kept
(contigs shorter than 100 kb are kept whole), as in the BlobToolKit pipeline. The
chunks are written to N fasta files of about equal size, so they can be BLASTed in
parallel as a Slurm array. Chunk names are <contig>_-_<offset>.

Usage: python3 chunk_fasta.py <assembly.fasta> <output_dir> <number_of_parts>
"""
import os
import sys

if len(sys.argv) != 4:
    sys.exit(__doc__)
fasta, outdir, nparts = sys.argv[1], sys.argv[2], int(sys.argv[3])
CHUNK, MAXC = 100_000, 10


def read_fasta(path):
    name, seq = None, []
    with open(path) as fh:
        for line in fh:
            if line.startswith(">"):
                if name:
                    yield name, "".join(seq)
                name, seq = line[1:].split()[0], []
            else:
                seq.append(line.strip())
    if name:
        yield name, "".join(seq)


chunks = []
for name, seq in read_fasta(fasta):
    L = len(seq)
    if L <= CHUNK:
        chunks.append((name, 0, seq))
        continue
    n = L // CHUNK
    picks = range(n) if n <= MAXC else sorted({round(i * (n - 1) / (MAXC - 1)) for i in range(MAXC)})
    for i in picks:
        chunks.append((name, i * CHUNK, seq[i * CHUNK:(i + 1) * CHUNK]))

os.makedirs(outdir, exist_ok=True)
outs = [open(os.path.join(outdir, "part_%03d.fa" % (i + 1)), "w") for i in range(nparts)]
load = [0] * nparts
for name, off, s in sorted(chunks, key=lambda c: -len(c[2])):
    i = load.index(min(load))
    outs[i].write(">%s_-_%d\n%s\n" % (name, off, s))
    load[i] += len(s)
for o in outs:
    o.close()
print("%d chunks, %.1f Mb to BLAST, %.1f-%.1f Mb per part"
      % (len(chunks), sum(load) / 1e6, min(load) / 1e6, max(load) / 1e6))
