# number of characters for output
WIDTH = 80

# number of digits of precision to show
FAIRSHARE_DIGITS = 3

# tuple of accounts that correspond to independent subtrees under the root account
SKIP_ROOT_ACCOUNTS = ("total", "cpu", "public-gpu")

# if set then will be displayed at bottom of output when walking the tree
MORE_INFO_URL = "https://researchcomputing.princeton.edu/support/knowledge-base/job-priority"

# specify the factors that determine job priority
FACTORS = ("AGE", "FAIRSHARE", "JOBSIZE", "QOS")

# remove root user from tree if it has zero usage
REMOVE_ROOT_USER = True

# list of cluster names to ignore
IGNORE_CLUSTERS = ()

# convert hostnames to formal names (match determined by startswith)
CLUSTER_RENAMINGS = {"adroit": "Adroit",
                     "della": "Della",
                     "stellar": "Stellar",
                     "stellarai": "StellarAI",
                     "tiger": "Tiger"}

# limit long tables to this number of rows when -A option is used
NUM_ROWS_TABLE_TRUNCATION = 27

# show users with zero usage (use -z to override)
SHOW_ZERO_USAGE = False
