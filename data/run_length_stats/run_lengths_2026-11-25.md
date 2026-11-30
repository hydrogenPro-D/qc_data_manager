# Run lengths on dataloggingDev

Read 2026-11-25. Electrodes with a verdict: **13909**, over vats 28, 29, 30. 19 more had none (0 % of the range) and take no part in any figure.

A run is an unbroken stretch of one kind in one vat, walked in marking order. An electrode nobody has ruled on is stepped over rather than ending the stretch either side of it.

## 28

4542 electrodes, 13.6 % of them bad.

### The spread

| | good runs | bad runs |
|---|---:|---:|
| runs | 64 | 63 |
| electrodes in them | 3924 | 618 |
| mean length | 61.3 | 9.8 |
| median | 26.5 | 5.0 |
| mode | 1 | 3 |
| standard deviation | 102.3 | 12.2 |
| shortest | 1 | 1 |
| longest | 602 | 60 |
| 10th percentile | 1.3 | 2.0 |
| 25th percentile | 9.0 | 3.0 |
| 50th percentile | 26.5 | 5.0 |
| 75th percentile | 79.2 | 10.0 |
| 90th percentile | 134.8 | 21.8 |
| 95th percentile | 203.7 | 37.0 |
| 99th percentile | 523.9 | 55.7 |

### How often it goes wrong

- A bad stretch starts every **61 electrodes** on average (the mean good run), **26** by the median.
- That is **13.9 bad stretches per 1000 electrodes**.
- A bad stretch lasts **9.8 electrodes** on average, **5** by the median, worst **60**.

- 99 % of the bad electrodes are in runs of 2 or more.
- 97 % of the bad electrodes are in runs of 3 or more.
- 90 % of the bad electrodes are in runs of 5 or more.
- 70 % of the bad electrodes are in runs of 10 or more.
- 48 % of the bad electrodes are in runs of 20 or more.

### Bad runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 6 | 6 | 1.0 % | ####################### |
| 2 | 6 | 12 | 1.9 % | ####################### |
| 3 | 11 | 33 | 5.3 % | ########################################## |
| 4 | 2 | 8 | 1.3 % | ######## |
| 5 | 7 | 35 | 5.7 % | ########################### |
| 6 | 3 | 18 | 2.9 % | ########### |
| 7 | 2 | 14 | 2.3 % | ######## |
| 8 | 4 | 32 | 5.2 % | ############### |
| 9 | 3 | 27 | 4.4 % | ########### |
| 10 | 4 | 40 | 6.5 % | ############### |
| 11 | 2 | 22 | 3.6 % | ######## |
| 13 | 1 | 13 | 2.1 % | #### |
| 14 | 1 | 14 | 2.3 % | #### |
| 15 | 1 | 15 | 2.4 % | #### |
| 16 | 1 | 16 | 2.6 % | #### |
| 19 | 1 | 19 | 3.1 % | #### |
| 21 | 1 | 21 | 3.4 % | #### |
| 22 | 1 | 22 | 3.6 % | #### |
| 24 | 1 | 24 | 3.9 % | #### |
| 28 | 1 | 28 | 4.5 % | #### |
| 38 | 1 | 38 | 6.1 % | #### |
| 41+ | 3 | 161 | 26.1 % | ########### |

### Good runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 7 | 7 | 0.2 % | ############# |
| 2 | 1 | 2 | 0.1 % | ## |
| 3 | 3 | 9 | 0.2 % | ###### |
| 5 | 3 | 15 | 0.4 % | ###### |
| 6 | 1 | 6 | 0.2 % | ## |
| 9 | 2 | 18 | 0.5 % | #### |
| 12 | 1 | 12 | 0.3 % | ## |
| 13 | 1 | 13 | 0.3 % | ## |
| 15 | 1 | 15 | 0.4 % | ## |
| 16 | 1 | 16 | 0.4 % | ## |
| 18 | 1 | 18 | 0.5 % | ## |
| 19 | 1 | 19 | 0.5 % | ## |
| 20 | 1 | 20 | 0.5 % | ## |
| 22 | 2 | 44 | 1.1 % | #### |
| 23 | 2 | 46 | 1.2 % | #### |
| 24 | 1 | 24 | 0.6 % | ## |
| 25 | 2 | 50 | 1.3 % | #### |
| 26 | 1 | 26 | 0.7 % | ## |
| 27 | 1 | 27 | 0.7 % | ## |
| 30 | 1 | 30 | 0.8 % | ## |
| 31 | 2 | 62 | 1.6 % | #### |
| 32 | 1 | 32 | 0.8 % | ## |
| 35 | 1 | 35 | 0.9 % | ## |
| 36 | 2 | 72 | 1.8 % | #### |
| 38 | 1 | 38 | 1.0 % | ## |
| 39 | 1 | 39 | 1.0 % | ## |
| 41+ | 22 | 3229 | 82.3 % | ########################################## |

### What a fixed interval would catch

Share of the bad ELECTRODES a test every N-th electrode lands on, weighted by run length.

| 1 in N | bad electrodes caught | electrodes tested per 1000 |
|---:|---:|---:|
| 4 | 97.0 % | 250 |
| 6 | 93.9 % | 167 |
| 8 | 90.6 % | 125 |
| 10 | 86.9 % | 100 |
| 12 | 82.7 % | 83 |
| 15 | 77.8 % | 67 |
| 20 | 71.0 % | 50 |
| 25 | 65.2 % | 40 |
| 30 | 60.1 % | 33 |
| 35 | 56.1 % | 29 |
| 40 | 52.8 % | 25 |
| 50 | 47.2 % | 20 |

## 29

4588 electrodes, 10.6 % of them bad.

### The spread

| | good runs | bad runs |
|---|---:|---:|
| runs | 59 | 58 |
| electrodes in them | 4101 | 487 |
| mean length | 69.5 | 8.4 |
| median | 24.0 | 5.0 |
| mode | 9 | 2 |
| standard deviation | 128.5 | 10.3 |
| shortest | 1 | 1 |
| longest | 610 | 52 |
| 10th percentile | 4.6 | 1.0 |
| 25th percentile | 13.0 | 2.0 |
| 50th percentile | 24.0 | 5.0 |
| 75th percentile | 68.5 | 10.0 |
| 90th percentile | 105.2 | 19.9 |
| 95th percentile | 310.0 | 31.6 |
| 99th percentile | 607.7 | 45.7 |

### How often it goes wrong

- A bad stretch starts every **70 electrodes** on average (the mean good run), **24** by the median.
- That is **12.6 bad stretches per 1000 electrodes**.
- A bad stretch lasts **8.4 electrodes** on average, **5** by the median, worst **52**.

- 98 % of the bad electrodes are in runs of 2 or more.
- 93 % of the bad electrodes are in runs of 3 or more.
- 91 % of the bad electrodes are in runs of 5 or more.
- 68 % of the bad electrodes are in runs of 10 or more.
- 42 % of the bad electrodes are in runs of 20 or more.

### Bad runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 9 | 9 | 1.8 % | ############################# |
| 2 | 13 | 26 | 5.3 % | ########################################## |
| 3 | 2 | 6 | 1.2 % | ###### |
| 4 | 1 | 4 | 0.8 % | ### |
| 5 | 6 | 30 | 6.2 % | ################### |
| 6 | 1 | 6 | 1.2 % | ### |
| 7 | 5 | 35 | 7.2 % | ################ |
| 8 | 3 | 24 | 4.9 % | ########## |
| 9 | 2 | 18 | 3.7 % | ###### |
| 10 | 2 | 20 | 4.1 % | ###### |
| 11 | 3 | 33 | 6.8 % | ########## |
| 12 | 1 | 12 | 2.5 % | ### |
| 13 | 2 | 26 | 5.3 % | ###### |
| 14 | 1 | 14 | 2.9 % | ### |
| 19 | 1 | 19 | 3.9 % | ### |
| 22 | 1 | 22 | 4.5 % | ### |
| 24 | 1 | 24 | 4.9 % | ### |
| 31 | 1 | 31 | 6.4 % | ### |
| 35 | 1 | 35 | 7.2 % | ### |
| 41+ | 2 | 93 | 19.1 % | ###### |

### Good runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 3 | 3 | 0.1 % | ###### |
| 2 | 1 | 2 | 0.0 % | ## |
| 3 | 2 | 6 | 0.1 % | #### |
| 5 | 1 | 5 | 0.1 % | ## |
| 6 | 1 | 6 | 0.1 % | ## |
| 9 | 4 | 36 | 0.9 % | ######## |
| 10 | 1 | 10 | 0.2 % | ## |
| 11 | 1 | 11 | 0.3 % | ## |
| 13 | 2 | 26 | 0.6 % | #### |
| 15 | 1 | 15 | 0.4 % | ## |
| 16 | 3 | 48 | 1.2 % | ###### |
| 17 | 2 | 34 | 0.8 % | #### |
| 19 | 1 | 19 | 0.5 % | ## |
| 20 | 3 | 60 | 1.5 % | ###### |
| 22 | 1 | 22 | 0.5 % | ## |
| 23 | 1 | 23 | 0.6 % | ## |
| 24 | 2 | 48 | 1.2 % | #### |
| 27 | 1 | 27 | 0.7 % | ## |
| 28 | 1 | 28 | 0.7 % | ## |
| 29 | 1 | 29 | 0.7 % | ## |
| 33 | 1 | 33 | 0.8 % | ## |
| 36 | 1 | 36 | 0.9 % | ## |
| 38 | 2 | 76 | 1.9 % | #### |
| 41+ | 22 | 3498 | 85.3 % | ########################################## |

### What a fixed interval would catch

Share of the bad ELECTRODES a test every N-th electrode lands on, weighted by run length.

| 1 in N | bad electrodes caught | electrodes tested per 1000 |
|---:|---:|---:|
| 4 | 95.6 % | 250 |
| 6 | 93.0 % | 167 |
| 8 | 89.7 % | 125 |
| 10 | 85.6 % | 100 |
| 12 | 81.4 % | 83 |
| 15 | 75.0 % | 67 |
| 20 | 67.6 % | 50 |
| 25 | 61.7 % | 40 |
| 30 | 56.9 % | 33 |
| 35 | 52.7 % | 29 |
| 40 | 48.5 % | 25 |
| 50 | 41.1 % | 20 |

## 30

4779 electrodes, 10.8 % of them bad.

### The spread

| | good runs | bad runs |
|---|---:|---:|
| runs | 62 | 61 |
| electrodes in them | 4263 | 516 |
| mean length | 68.8 | 8.5 |
| median | 27.5 | 5.0 |
| mode | 1 | 2 |
| standard deviation | 129.2 | 8.8 |
| shortest | 1 | 1 |
| longest | 673 | 44 |
| 10th percentile | 3.0 | 2.0 |
| 25th percentile | 13.5 | 3.0 |
| 50th percentile | 27.5 | 5.0 |
| 75th percentile | 53.0 | 11.0 |
| 90th percentile | 126.1 | 18.0 |
| 95th percentile | 334.7 | 22.0 |
| 99th percentile | 588.2 | 44.0 |

### How often it goes wrong

- A bad stretch starts every **69 electrodes** on average (the mean good run), **28** by the median.
- That is **12.8 bad stretches per 1000 electrodes**.
- A bad stretch lasts **8.5 electrodes** on average, **5** by the median, worst **44**.

- 99 % of the bad electrodes are in runs of 2 or more.
- 96 % of the bad electrodes are in runs of 3 or more.
- 87 % of the bad electrodes are in runs of 5 or more.
- 69 % of the bad electrodes are in runs of 10 or more.
- 26 % of the bad electrodes are in runs of 20 or more.

### Bad runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 5 | 5 | 1.0 % | ####################### |
| 2 | 9 | 18 | 3.5 % | ########################################## |
| 3 | 9 | 27 | 5.2 % | ########################################## |
| 4 | 4 | 16 | 3.1 % | ################### |
| 5 | 5 | 25 | 4.8 % | ####################### |
| 6 | 1 | 6 | 1.2 % | ##### |
| 7 | 3 | 21 | 4.1 % | ############## |
| 8 | 3 | 24 | 4.7 % | ############## |
| 9 | 2 | 18 | 3.5 % | ######### |
| 10 | 1 | 10 | 1.9 % | ##### |
| 11 | 5 | 55 | 10.7 % | ####################### |
| 12 | 1 | 12 | 2.3 % | ##### |
| 13 | 2 | 26 | 5.0 % | ######### |
| 14 | 1 | 14 | 2.7 % | ##### |
| 15 | 1 | 15 | 2.9 % | ##### |
| 16 | 2 | 32 | 6.2 % | ######### |
| 18 | 1 | 18 | 3.5 % | ##### |
| 19 | 2 | 38 | 7.4 % | ######### |
| 22 | 1 | 22 | 4.3 % | ##### |
| 26 | 1 | 26 | 5.0 % | ##### |
| 41+ | 2 | 88 | 17.1 % | ######### |

### Good runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 4 | 4 | 0.1 % | ######## |
| 2 | 2 | 4 | 0.1 % | #### |
| 3 | 3 | 9 | 0.2 % | ###### |
| 5 | 4 | 20 | 0.5 % | ######## |
| 8 | 1 | 8 | 0.2 % | ## |
| 9 | 1 | 9 | 0.2 % | ## |
| 13 | 1 | 13 | 0.3 % | ## |
| 15 | 4 | 60 | 1.4 % | ######## |
| 16 | 1 | 16 | 0.4 % | ## |
| 18 | 4 | 72 | 1.7 % | ######## |
| 19 | 1 | 19 | 0.4 % | ## |
| 20 | 2 | 40 | 0.9 % | #### |
| 23 | 1 | 23 | 0.5 % | ## |
| 25 | 1 | 25 | 0.6 % | ## |
| 27 | 1 | 27 | 0.6 % | ## |
| 28 | 1 | 28 | 0.7 % | ## |
| 29 | 1 | 29 | 0.7 % | ## |
| 30 | 1 | 30 | 0.7 % | ## |
| 34 | 2 | 68 | 1.6 % | #### |
| 36 | 1 | 36 | 0.8 % | ## |
| 37 | 1 | 37 | 0.9 % | ## |
| 38 | 1 | 38 | 0.9 % | ## |
| 39 | 1 | 39 | 0.9 % | ## |
| 41+ | 22 | 3609 | 84.7 % | ########################################## |

### What a fixed interval would catch

Share of the bad ELECTRODES a test every N-th electrode lands on, weighted by run length.

| 1 in N | bad electrodes caught | electrodes tested per 1000 |
|---:|---:|---:|
| 4 | 96.2 % | 250 |
| 6 | 92.4 % | 167 |
| 8 | 89.1 % | 125 |
| 10 | 85.4 % | 100 |
| 12 | 81.5 % | 83 |
| 15 | 75.1 % | 67 |
| 20 | 65.3 % | 50 |
| 25 | 57.0 % | 40 |
| 30 | 50.5 % | 33 |
| 35 | 45.7 % | 29 |
| 40 | 42.1 % | 25 |
| 50 | 35.1 % | 20 |

## All vats

13909 electrodes, 11.7 % of them bad.

### The spread

| | good runs | bad runs |
|---|---:|---:|
| runs | 185 | 182 |
| electrodes in them | 12288 | 1621 |
| mean length | 66.4 | 8.9 |
| median | 27.0 | 5.0 |
| mode | 1 | 2 |
| standard deviation | 119.8 | 10.5 |
| shortest | 1 | 1 |
| longest | 673 | 60 |
| 10th percentile | 3.0 | 1.0 |
| 25th percentile | 12.0 | 2.0 |
| 50th percentile | 27.0 | 5.0 |
| 75th percentile | 72.0 | 11.0 |
| 90th percentile | 127.8 | 19.0 |
| 95th percentile | 290.6 | 30.8 |
| 99th percentile | 606.6 | 52.2 |

### How often it goes wrong

- A bad stretch starts every **66 electrodes** on average (the mean good run), **27** by the median.
- That is **13.1 bad stretches per 1000 electrodes**.
- A bad stretch lasts **8.9 electrodes** on average, **5** by the median, worst **60**.

- 99 % of the bad electrodes are in runs of 2 or more.
- 95 % of the bad electrodes are in runs of 3 or more.
- 90 % of the bad electrodes are in runs of 5 or more.
- 69 % of the bad electrodes are in runs of 10 or more.
- 39 % of the bad electrodes are in runs of 20 or more.

### Bad runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 20 | 20 | 1.2 % | ############################## |
| 2 | 28 | 56 | 3.5 % | ########################################## |
| 3 | 22 | 66 | 4.1 % | ################################# |
| 4 | 7 | 28 | 1.7 % | ########## |
| 5 | 18 | 90 | 5.6 % | ########################### |
| 6 | 5 | 30 | 1.9 % | ######## |
| 7 | 10 | 70 | 4.3 % | ############### |
| 8 | 10 | 80 | 4.9 % | ############### |
| 9 | 7 | 63 | 3.9 % | ########## |
| 10 | 7 | 70 | 4.3 % | ########## |
| 11 | 10 | 110 | 6.8 % | ############### |
| 12 | 2 | 24 | 1.5 % | ### |
| 13 | 5 | 65 | 4.0 % | ######## |
| 14 | 3 | 42 | 2.6 % | #### |
| 15 | 2 | 30 | 1.9 % | ### |
| 16 | 3 | 48 | 3.0 % | #### |
| 18 | 1 | 18 | 1.1 % | ## |
| 19 | 4 | 76 | 4.7 % | ###### |
| 21 | 1 | 21 | 1.3 % | ## |
| 22 | 3 | 66 | 4.1 % | #### |
| 24 | 2 | 48 | 3.0 % | ### |
| 26 | 1 | 26 | 1.6 % | ## |
| 28 | 1 | 28 | 1.7 % | ## |
| 31 | 1 | 31 | 1.9 % | ## |
| 35 | 1 | 35 | 2.2 % | ## |
| 38 | 1 | 38 | 2.3 % | ## |
| 41+ | 7 | 342 | 21.1 % | ########## |

### Good runs by length

| length | runs | electrodes | share of electrodes | |
|---:|---:|---:|---:|:---|
| 1 | 14 | 14 | 0.1 % | ######### |
| 2 | 4 | 8 | 0.1 % | ### |
| 3 | 8 | 24 | 0.2 % | ##### |
| 5 | 8 | 40 | 0.3 % | ##### |
| 6 | 2 | 12 | 0.1 % | # |
| 8 | 1 | 8 | 0.1 % | # |
| 9 | 7 | 63 | 0.5 % | #### |
| 10 | 1 | 10 | 0.1 % | # |
| 11 | 1 | 11 | 0.1 % | # |
| 12 | 1 | 12 | 0.1 % | # |
| 13 | 4 | 52 | 0.4 % | ### |
| 15 | 6 | 90 | 0.7 % | #### |
| 16 | 5 | 80 | 0.7 % | ### |
| 17 | 2 | 34 | 0.3 % | # |
| 18 | 5 | 90 | 0.7 % | ### |
| 19 | 3 | 57 | 0.5 % | ## |
| 20 | 6 | 120 | 1.0 % | #### |
| 22 | 3 | 66 | 0.5 % | ## |
| 23 | 4 | 92 | 0.7 % | ### |
| 24 | 3 | 72 | 0.6 % | ## |
| 25 | 3 | 75 | 0.6 % | ## |
| 26 | 1 | 26 | 0.2 % | # |
| 27 | 3 | 81 | 0.7 % | ## |
| 28 | 2 | 56 | 0.5 % | # |
| 29 | 2 | 58 | 0.5 % | # |
| 30 | 2 | 60 | 0.5 % | # |
| 31 | 2 | 62 | 0.5 % | # |
| 32 | 1 | 32 | 0.3 % | # |
| 33 | 1 | 33 | 0.3 % | # |
| 34 | 2 | 68 | 0.6 % | # |
| 35 | 1 | 35 | 0.3 % | # |
| 36 | 4 | 144 | 1.2 % | ### |
| 37 | 1 | 37 | 0.3 % | # |
| 38 | 4 | 152 | 1.2 % | ### |
| 39 | 2 | 78 | 0.6 % | # |
| 41+ | 66 | 10336 | 84.1 % | ########################################## |

### What a fixed interval would catch

Share of the bad ELECTRODES a test every N-th electrode lands on, weighted by run length.

| 1 in N | bad electrodes caught | electrodes tested per 1000 |
|---:|---:|---:|
| 4 | 96.3 % | 250 |
| 6 | 93.1 % | 167 |
| 8 | 89.8 % | 125 |
| 10 | 86.1 % | 100 |
| 12 | 81.9 % | 83 |
| 15 | 76.1 % | 67 |
| 20 | 68.1 % | 50 |
| 25 | 61.5 % | 40 |
| 30 | 56.1 % | 33 |
| 35 | 51.8 % | 29 |
| 40 | 48.1 % | 25 |
| 50 | 41.5 % | 20 |

## What the sampler actually sees

The same vats counted in tests rather than in electrodes. A rig verdict is the only thing the adaptive rule is shown, so these are the numbers its thresholds are in.

| vat | tests | failed | fail rate | median gap between tests | median pass streak | longest pass streak | longest fail streak |
|---|---:|---:|---:|---:|---:|---:|---:|
| 28 | 373 | 75 | 20.1 % | 20 | 5 | 50 | 10 |
| 29 | 269 | 49 | 18.2 % | 36 | 4 | 37 | 4 |
| 30 | 299 | 65 | 21.7 % | 29 | 4 | 54 | 6 |
