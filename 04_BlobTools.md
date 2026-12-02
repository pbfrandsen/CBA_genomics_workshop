# Identifying contaminants with BlobTools

[BlobTools](https://github.com/DRL/blobtools) combines the read-depth, GC content, and closest taxonomic match of each contig to identify likely contaminants. Full documentation can be found [here](https://blobtools.readme.io/docs/what-is-blobtools).

Note: The Blast and Minimap2 steps can run independently of each other, so go ahead and get both of those running. Searching every contig end to end against the whole nucleotide database can take days for a large genome, so we BLAST a sample of each contig instead, split into many small jobs that run at the same time. This usually finishes in a few hours. Feel free to look through the rest of the steps and explore some of the example ouputs found in `/grphome/fslg_nanopore/nobackup/archive/genomics_workshop_byu_may_24/blobtools`

First, let's make a directory for our output:

```
mkdir blobtools
cd blobtools
```

## Blast
BlobTools uses BLAST hits to give each contig a taxonomic label. Instead of searching every contig from end to end, we do three things to make the search much faster:

1. **Search a sample of each contig.** Each contig is cut into 100 kb chunks and up to 10 evenly spaced chunks are kept (contigs shorter than 100 kb are kept whole). This is what the BlobToolKit pipeline does, and it is plenty to tell where a contig comes from.
2. **Split the search into many small jobs.** The chunks are divided into parts of about equal size, and each part is searched by its own job in a Slurm *array*, so they all run at the same time.
3. **Search `core_nt` instead of `nt`.** `core_nt` is NCBI's smaller version of the nucleotide database (about a quarter of the size on our cluster). It leaves out most whole-genome sequencing data from eukaryotes but keeps what we need to spot bacteria and other contaminants.

### 1. Cut the assembly into chunks
Download the chunking script into your blobtools directory:
```
curl -O https://raw.githubusercontent.com/pbfrandsen/CBA_genomics_workshop/main/scripts/chunk_fasta.py
```

Then make the chunks and split them into 24 parts:
```
python3 chunk_fasta.py <path_to_contigs> parts 24
```

Explanation of inputs:

```
<path_to_contigs>: your genome assembly (FASTA)
parts: output directory; the parts are written as parts/part_001.fa, parts/part_002.fa, ...
24: number of parts. Each part becomes one job in the array below. 24 works well for
    most insect genomes; use more parts (for example 48 or 96) for genomes over 1 Gb.
```

The script prints how many chunks it made and how much sequence will be searched.

For the example *Arctopsyche* assembly (514 Mb), this makes 1,294 chunks totaling 80 Mb, about 3.3 Mb per part.

### 2. BLAST each part as an array job
Create a job script:
```
nano blast_array.job
```
Copy the script below into the file. Make sure to edit it to include your own email, and set `--array=1-24` to the number of parts you made in step 1.

```
#!/bin/bash

#SBATCH --time=24:00:00   # walltime
#SBATCH --ntasks=8   # number of processor cores (i.e. tasks)
#SBATCH --nodes=1   # number of nodes
#SBATCH --mem-per-cpu=8192M   # memory per CPU core
#SBATCH --array=1-24   # one job per part: must match the number of parts from step 1
#SBATCH -J "BlobTools blast"   # job name
#SBATCH -o blast_%A_%a.out   # one log file per part
#SBATCH --mail-user=<youremail@email.com>   # email address
#SBATCH --mail-type=FAIL


# LOAD MODULES, INSERT CODE, AND RUN YOUR PROGRAMS HERE
source /grphome/fslg_pws472/.bashrc
conda activate blast
export BLASTDB=/apps/blast/databases

# each job in the array searches one part: 1 -> part_001.fa, 2 -> part_002.fa, ...
N=$(printf "%03d" $SLURM_ARRAY_TASK_ID)

blastn \
-task megablast \
-db /apps/blast/databases/core_nt \
-query parts/part_$N.fa \
-outfmt "6 qseqid staxids bitscore std" \
-max_target_seqs 20 \
-max_hsps 1 \
-evalue 1e-20 \
-num_threads $SLURM_NTASKS \
-out parts/part_$N.blast.out
```

Explanation of inputs:

```
--array: run one copy of the job for each number (1 to 24); $SLURM_ARRAY_TASK_ID is that number
-db: NCBI core nucleotide database
-query: one part of the chunked assembly
-outfmt: format of the output file (important for blobtools)
-max_target_seqs: Number of aligned sequences to keep.
-max_hsps: Maximum number of HSPs (alignments) to keep for any single query-subject pair.
-num_threads: number of CPUs
-out: name of the output file for this part
```
Start the jobs by running:

```
sbatch blast_array.job
```

You can follow the jobs with `squeue -u $USER`; each part shows up as `<jobid>_<part number>`. If one part fails or runs out of time, you only need to rerun that part, for example `sbatch --array=7 blast_array.job`.

For the example *Arctopsyche* assembly, each part took 1–2 hours and all 24 were done within 2 hours of starting. Run time depends on how many jobs the cluster lets you run at once, so yours may take longer if some parts wait in the queue.

### 3. Combine the results
When all of the parts have finished, check that every part produced an output file (the two numbers should match):
```
ls parts/part_*.fa | wc -l
ls parts/part_*.blast.out | wc -l
```

Then combine them into one file for BlobTools:
```
cat parts/part_*.blast.out | sed 's/_-_[0-9]*\t/\t/g' > <genome_name>.blast.out
```

The `sed` command removes the `_-_<offset>` that the chunking script added to each chunk name, so every hit is assigned back to the contig it came from.

## Minimap2
BlobTools will use the alignment data from Minimap2 to calculate the sequencing coverage for each contig. Minimap2 is installed on the cluster as a module, so there is nothing to download.

Create a job script to map the reads to the genome:
```
nano map_contigs.job
```

Copy the script below into the file. Make sure to edit it to include your own email and file paths.

```
#!/bin/bash

#SBATCH --time=15:00:00   # walltime
#SBATCH --ntasks=20   # number of processor cores (i.e. tasks)
#SBATCH --nodes=1   # number of nodes
#SBATCH --mem-per-cpu=5144M   # memory per CPU core
#SBATCH -J "BlobTools minimap2"   # job name
#SBATCH --mail-user=<youremail@email.com>   # email address
#SBATCH --mail-type=BEGIN
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL


# Set the max number of threads to use for programs using OpenMP. Should be <= ppn. Does nothing if the program doesn't use OpenMP.
export OMP_NUM_THREADS=$SLURM_CPUS_ON_NODE

# LOAD MODULES, INSERT CODE, AND RUN YOUR PROGRAMS HERE


module load samtools minimap2/2.28

minimap2 \
-ax map-hifi \
-t $SLURM_NTASKS \
<path_to_contigs> \
<path_to_raw_sequencing_reads> \
| samtools sort -@$SLURM_NTASKS -O BAM -o <genome_name>_sorted.bam

samtools index <genome_name>_sorted.bam
```

Explanation of inputs:

```
minimap2
-ax: preset configuration to map hifi reads to genomes.
-t: number of threads to use.
samtools
sort: sort command
-@: number of threads to use.
-O: output format.
-o: name of the outputformat
index: index command
```

You can then submit the job with:

```
sbatch map_contigs.job
```

## BlobTools
### Creating the database
Now we will combine our previous outputs to create a BlobTools database. 

To do this, create a job script to run BlobTools:

```
nano blobDB.job
```

Copy the script below into the file. Make sure to edit it to include your own email and file paths.

```
#!/bin/bash

#SBATCH --time=24:00:00   # walltime
#SBATCH --ntasks=1   # number of processor cores (i.e. tasks)
#SBATCH --nodes=1   # number of nodes
#SBATCH --mem-per-cpu=12288M   # memory per CPU core
#SBATCH -J "blobplots"   # job name
#SBATCH --mail-user=<youremail@email.com>   # email address
#SBATCH --mail-type=BEGIN
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL


# Set the max number of threads to use for programs using OpenMP. Should be <= ppn. Does nothing if the program doesn't use OpenMP.
export OMP_NUM_THREADS=$SLURM_CPUS_ON_NODE

# LOAD MODULES, INSERT CODE, AND RUN YOUR PROGRAMS HERE

source /grphome/fslg_pws472/.bashrc
conda activate blobtools

blobtools create -i <path_to_genome_fasta> \
-b <path to minimap2 output in BAM format> \
-t <path to blast output> \
-o <genome name>_blobplot
```
Explanation of inputs:

```
-i: genome assembly (fasta)
-b: mapped reads to genome assembly (bam)
-t: hits output file from a search algorith (i.e blastn). hit file is a TSV file which links sequence IDs in a assembly to NCBI TaxIDs, with a given score.
-o: path and/or name of the blobtools database.
```

You can submit this job with:

```
sbatch blobDB.job
```

### Making the plots

```
source /grphome/fslg_pws472/.bashrc
conda activate blobtools
mkdir plots
blobtools plot -i <genome name>_blobplot.blobDB.json -o plots/
```

To view the PNG outputs, you will need to download them to your own computer. To do this, open up command prompt on your own machine and use the following command:

```
scp [USERID]@ssh.rc.byu.edu:<path to blobtools folder>/plots/* <path to where you want to save these on your computer>
```

You will then need to enter you password and a verification code for the files to copy over. Open up the PNGs to view possible contaminant contigs.


### Filtering out contaminant contigs
Create a table view of the json database. You can choose the taxonomic level that will work best for filtering out contaminants. The availale options are listed in the explanation of the inputs.

```
blobtools view -i <blobDB in json format> -r <desired taxonomic level>
```

Explanation of inputs:

```
-i, --input <BLOBDB>        BlobDB file (created with "blobtools create")
-r, --rank <TAXRANK>...     Taxonomic rank(s) at which output will be written.
                                    (supported: 'species', 'genus', 'family', 'order',
                                    'phylum', 'superkingdom', 'all') [default: phylum]
```

(Additional options can be seen at https://blobtools.readme.io/docs/view)

We can now filter through the table to identify which contigs are likely contaminants. Choose the taxon your organism *does* belong to (at whatever taxonomic level you chose when creating the table).
````bash
grep -v <DESIRED_TAXON> <blobDB ending in .table.txt>
````
The -v option inverts the grep results so that rows *with* the taxon are *excluded*. This leaves you with a list of contanimant contigs. To isolate just the contig names, do the following:

```
grep -v <DESIRED_TAXON> <blobDB ending in .table.txt> | awk '{print $1}' > contaminant_contigs.txt
```

BlobTools has a built-in module called **seqfilter** to filter your genome based on a list like this.

```
blobtools seqfilter -i <genome_name>.fasta -l contaminant_contigs.txt -v
```

Explanation of inputs:

```
-i, --infile <FASTA>        FASTA file of sequences (Headers are split at whitespaces)
-l, --list <LIST>           TXT file containing headers of sequences to keep (or to discard since we will use the -v option)
-v, --invert                Invert filtering (Sequences w/ headers NOT in list)
```

You can also pursue other options for filtering out contaminants, such as setting thresholds for GC content or sequencing coverage and the removing contigs that fall oustide of your parameters.