import argparse
from functools import partial
import os
import sys
import textwrap

import config as c
from sharetree import ShareTree, ShareTreeError
#from single_job import SingleJobBreakdown
from utilities import get_cluster_name, title_with_bars

try:
    from blessed import Terminal
    blessed_is_available = True
except ModuleNotFoundError:
    blessed_is_available = False


if __name__ == "__main__":

    d = "myshare explains Slurm queue times and shows usage by user and account"
    formatter = partial(argparse.HelpFormatter, width=c.WIDTH)
    parser = argparse.ArgumentParser(description=d, formatter_class=formatter)
    parser.add_argument("-u", "--user", type=str, default=os.environ.get("USER"),
                        help="username of the user (default is the current user)")
    parser.add_argument("-t", "--tree", action="store_true",
                        help="print the sshare tree and exit")
    parser.add_argument("-A", "--account", type=str, default=None,
                        help="show usage of all users under an account")
    parser.add_argument("-g", "--group-by-account", action="store_true",
                        help="group by account (modifies the -A option)")
    parser.add_argument("-s", "--shares", action="store_true",
                        help="show high-level accounts sorted by shares")
    parser.add_argument("-a", "--show-all-rows", action="store_true",
                        help="show all rows of the table by disabling row truncation")
    parser.add_argument("-z", "--show-zero-usage", action="store_true",
                        help="show users and accounts with zero usage")
    parser.add_argument("-c", "--concise", action="store_true",
                        help="only show the top-level table")
    parser.add_argument("-k", "--skip-accounts", type=str, default=None, metavar="ACCOUNTS",
                        help="comma-separated list of high-level accounts to skip")
    only_help = ("only show results for this account when a user has multiple "
                 "accounts (use the account name one level above the user level)")
    parser.add_argument("-o", "--only", type=str, default=None, metavar="ACCOUNT",
                        help=only_help)
    parser.add_argument("-e", "--expert", action="store_true",
                        help="run in expert mode with the full tree (no subtrees removed)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="show more details")
    args = parser.parse_args()
    if args.group_by_account and args.account is None:
        print("The -g flag can only be used when -A <account> is specified.")
        sys.exit(1)

    # move to utilities (must execute full for loop to handle stellar and stellarai)
    cluster_name = get_cluster_name()
    if args.verbose:
        print(f"INFO: Raw cluster name is {cluster_name}")
    cname = cluster_name
    for cluster in c.CLUSTER_RENAMINGS:
        if cluster_name.startswith(cluster):
            cname = c.CLUSTER_RENAMINGS[cluster]
    cluster_name = cname
    if args.verbose:
        print(f"INFO: Cluster name is {cluster_name}")

    if hasattr(c, "IGNORE_CLUSTERS"):
        if isinstance(c.IGNORE_CLUSTERS, str):
            c.IGNORE_CLUSTERS = tuple(c.IGNORE_CLUSTERS)
        ignore: str
        for ignore in c.IGNORE_CLUSTERS:
            if ignore in cluster_name:
                print(f"INFO: This command is not available on the {ignore} cluster.")
                sys.exit(0)

    term = Terminal()
    mytree = ShareTree()

    use_cache_file = False
    if use_cache_file:
        """For offline development, run the command below:
           sshare -a -l -n -o Account,User,RawShares,NormShares,RawUsage,EffectvUsage,FairShare,LevelFS > sshare.txt
        """
        with open("sshare_tiger.txt", "r", encoding="utf8") as fp:
            text = fp.read()
            mytree.get_raw_data(text)
    else:
        mytree.get_raw_data()

    try:
        mytree.parse(args.user, args.verbose)
    except ShareTreeError as e:
        print(f"ERROR: {e}")
        sys.exit(1)


    ### TODO HACK ###
    if False and cluster_name == "Della" and not args.expert:
        # GPU
        mn, mx = mytree.min_max_fairshare(mytree.tree["gpu (--)"])
        mn = float(mn) if mn != "--" else mn
        mx = float(mx) if mx != "--" else mx
        for nid in mytree.tree.expand_tree(nid="gpu (--)"):
            if nid == "gpu (--)":
                continue  # skip the parent node itself
            node = mytree.tree[nid]
            if node.data.fair_share != "--":
                node.data.fair_share = (float(node.data.fair_share) - mn) / (mx - mn)
                if node.data.fair_share < 0:
                    node.data.fair_share = 0
                if node.data.fair_share > 1:
                    node.data.fair_share = 1
                node.data.fair_share = str(node.data.fair_share)
        # CPU
        mn, mx = mytree.min_max_fairshare(mytree.tree["cpu (--)"])
        mn = float(mn) if mn != "--" else mn
        mx = float(mx) if mx != "--" else mx
        for nid in mytree.tree.expand_tree(nid="cpu (--)"):
            if nid == "cpu (--)":
                continue  # skip the parent node itself
            node = mytree.tree[nid]
            if node.data.fair_share != "--":
                node.data.fair_share = (float(node.data.fair_share) - mn) / (mx - mn)
                if node.data.fair_share < 0:
                    node.data.fair_share = 0
                if node.data.fair_share > 1:
                    node.data.fair_share = 1
                node.data.fair_share = str(node.data.fair_share)
    ### END  HACK ###

    if c.REMOVE_ROOT_USER and not args.expert:
        mytree.remove_root_user(args.verbose)
    if cluster_name == "Della" and not args.expert:
        num_before = len(mytree.root_to_user_paths)
        _ = mytree.tree.remove_subtree("ailab (--)")
        _ = mytree.tree.remove_subtree("pli (--)")
        _ = mytree.tree.remove_subtree("pli-p (--)")
        _ = mytree.tree.remove_subtree("pli-c (--)")
        mytree.root_to_user_paths = [path for path in mytree.root_to_user_paths if "ailab (--)" not in "".join(path)]
        mytree.root_to_user_paths = [path for path in mytree.root_to_user_paths if "pli (--)"   not in "".join(path)]
        mytree.root_to_user_paths = [path for path in mytree.root_to_user_paths if "pli-c (--)" not in "".join(path)]
        mytree.root_to_user_paths = [path for path in mytree.root_to_user_paths if "pli-p (--)" not in "".join(path)]
        mytree.num_accounts = len(mytree.root_to_user_paths)
        if num_before - mytree.num_accounts:
            print("INFO: myshare currently skips PLI and AILAB accounts")
    elif cluster_name == "Stellar" and not args.expert:
        num_before = len(mytree.root_to_user_paths)
        _ = mytree.tree.remove_subtree("cimes (--)")
        mytree.root_to_user_paths = [path for path in mytree.root_to_user_paths if "cimes (--)" not in "".join(path)]
        mytree.num_accounts = len(mytree.root_to_user_paths)
        if num_before - mytree.num_accounts:
            print("INFO: myshare currently skips CIMES accounts")
    elif cluster_name == "Tiger" and not args.expert:
        num_before = len(mytree.root_to_user_paths)
        _ = mytree.tree.remove_subtree("cimes (--)")
        mytree.root_to_user_paths = [path for path in mytree.root_to_user_paths if "cimes (--)" not in "".join(path)]
        mytree.num_accounts = len(mytree.root_to_user_paths)
        if num_before - mytree.num_accounts:
            print("INFO: myshare currently skips CIMES accounts")
    if args.tree:
        print(mytree.print_tree())
        sys.exit(0)
    if args.verbose:
        print(mytree.print_tree())
        print(mytree.analyze())
    if mytree.num_accounts == 0:
        print(f"User {args.user!r} not found in the sshare tree. Try a different user:\n\n"
              "    $ myshare -u <USER>\n\n"
              "To see all users:\n\n"
              "    $ myshare --tree")
        if args.account is None:
            sys.exit(1)


    #################
    ## S H A R E S ##
    #################
    if args.shares:
        print(title_with_bars("  S H A R E S  "))
        for num_accounts_shown, path in enumerate(mytree.root_to_user_paths):
            if args.only and f"{args.only} (--)" != path[-2]:
                continue
            if args.verbose:
                print("INFO: The -v flag has no effect on -s or --shares.")
            node_id_top_level = mytree.get_top_level_node_id(path,
                                                             c.SKIP_ROOT_ACCOUNTS,
                                                             args.skip_accounts)
            mytree.draw_subtree(node_id_top_level, path, args.user, details=False)
            down = "\u2193"
            print(f"The table below ({down}) shows the accounts sorted by Shares:\n")
            accounts_to_color = tuple([p.split()[0] for p in path[:-1] if p != "root (--)"])
            fields_shares = ("Account", "Shares", "ActiveUsers")
            table = mytree.get_descendants_table(node_id=node_id_top_level,
                                                 decimals=2,
                                                 sort_by="RawShares",
                                                 accounts_to_color=accounts_to_color,
                                                 user_as_account=True,
                                                 output_width=c.WIDTH,
                                                 fields=fields_shares)
            print(table)
            if args.only is None and mytree.num_accounts > 1 and \
               num_accounts_shown + 1 < mytree.num_accounts:
                print("\n\n")
                print("─" * c.WIDTH)
                next_acc = "  N E X T    A C C O U N T  ".center(c.WIDTH, "─")
                print(next_acc)
                print("─" * c.WIDTH)
        sys.exit(0)


    ###################
    ## A C C O U N T ##
    ###################
    if args.account:
        if args.group_by_account:
            print(title_with_bars("  U S A G E    B Y    A C C O U N T  "))
        else:
            print(title_with_bars("  U S A G E    B Y    U S E R  "))
        node_id = f"{args.account} (--)"
        if node_id in mytree.tree:
            # Since accounts have unique names, forming accounts_to_color in
            # the way below is fine. The username is excluded since that is
            # stored in user_to_color. The "root" account is excluded.
            accounts_to_color = tuple({acc.split()[0]
                                       for path in mytree.root_to_user_paths
                                       for acc in path[1:-1]})
            table = mytree.get_descendants_table(node_id=node_id,
                                                 decimals=1,
                                                 sort_by="Usage",
                                                 user_to_color=args.user,
                                                 accounts_to_color=accounts_to_color,
                                                 group_by_account=args.group_by_account,
                                                 args_account=args.account,
                                                 show_zero_usage=args.show_zero_usage,
                                                 output_width=c.WIDTH)
            mytree.print_account_table(table,
                                       args.account,
                                       args.group_by_account,
                                       show_all_rows=args.show_all_rows,
                                       show_zero_usage=args.show_zero_usage)
        else:
            valid_accounts = mytree.get_valid_accounts(c.SKIP_ROOT_ACCOUNTS)
            msg = mytree.invalid_account_message(args.account,
                                                 valid_accounts,
                                                 group_by_account=args.group_by_account,
                                                 output_width=c.WIDTH)
            print(msg)
            sys.exit(1)
        sys.exit(0)


    #############
    ## U S E R ##
    #############
    print(title_with_bars("  M Y    S H A R E  "))
    for num_accounts_shown, path in enumerate(mytree.root_to_user_paths):
        if args.only and f"{args.only} (--)" != path[-2]:
            continue
        node_id = path[-1]
        node_id_top_level = mytree.get_top_level_node_id(path,
                                                         c.SKIP_ROOT_ACCOUNTS,
                                                         args.skip_accounts)
        if node_id_top_level in path:
            idx = path.index(node_id_top_level)
            path_skip = path[idx:]
        mytree.draw_subtree(node_id_top_level, path, args.user)
        fs = mytree.tree[node_id].data.fair_share
        print(mytree.format_fairshare_line(fs))
        if cluster_name != "Della":
            print()
        if cluster_name == "Stellar" and not args.expert:
            msg = ('All Stellar users are organized within a single '
                   'account hierarchy. However, the "cimes", "pppl", and "pu" '
                   'accounts each have dedicated compute nodes, making '
                   'differences in Fairshare values less relevant. '
                   'The "cimes" account (not shown) is typically '
                   'assigned Fairshare values ranging from 0.75 and 1.')
            print(textwrap.fill(msg, width=c.WIDTH), end="")
        elif cluster_name == "Della" and not args.expert:
            pass
        else:
            print(mytree.explain(fs))
        top_level_shares = mytree.get_top_level_shares(node_id_top_level, path)
        #print(f"Top-level shares: {top_level_shares}")
        print()

        accnt = node_id_top_level.split()[0]
        accnt, ratio, _, pct = top_level_shares.split()
        accnt = accnt.replace(":", "")
        shares_accnt, shares_total = ratio.split("/")
        tot = int(shares_total)
        pct_raw = 100 * int(shares_accnt) / tot if tot != 0 else 0.0
        one_level_down_idx = path.index(node_id_top_level) + 1
        one_level_down_nid = path[one_level_down_idx]
        levelfs = float(mytree.tree[one_level_down_nid].data.level_fs)
        inverse_levelfs = round(1/levelfs, 1) if levelfs > 0 else 0
        only_switch = " only " if pct_raw < 10 else " "
        decimals = 2 if pct_raw < 1 else 1
        pct_fmt = f"{pct_raw:.{decimals}f}".rstrip("0").rstrip(".")

        if round(float(fs), 3) > 0.75:
            msg = (f'Note that the "{accnt}" account holds {shares_accnt} of the {shares_total} shares '
                   f'on {cluster_name}. This corresponds to an expected usage of {shares_accnt}/{shares_total} = {pct_fmt}% '
                   f'when the cluster is fully utilized.')
        elif round(float(fs), 3) > 0.50:
            msg = (f'Note that the "{accnt}" account holds{only_switch}{shares_accnt} of the {shares_total} shares '
                   f'on {cluster_name}. This corresponds to an expected usage of {shares_accnt}/{shares_total} = {pct_fmt}% '
                   f'when the cluster is fully utilized.')
            if inverse_levelfs > 1:
                msg += (f' However, "{accnt}" is currently over-served by a factor of '
                        f'{inverse_levelfs}.')
            msg += ' Your jobs must wait in the queue until they accumulate enough priority to run.'
        elif round(float(fs), 3) > 0.25:
            somewhat = " somewhat " if 0.4 <= float(fs) < 0.5 else " "
            msg = (f'The "{accnt}" account holds{only_switch}{shares_accnt} of the {shares_total} shares '
                   f'on {cluster_name}. This corresponds to an expected usage of {shares_accnt}/{shares_total} = {pct_fmt}% '
                   f'when the cluster is fully utilized.')
            if inverse_levelfs > 1 and cluster_name == "Della":
                msg += (f' However, "{accnt}" is currently over-served by a factor of {inverse_levelfs}.')
            elif inverse_levelfs > 1:
                msg += (f' However, "{accnt}" is currently '
                        f'over-served by a factor of {inverse_levelfs}, resulting in your{somewhat}low fairshare value '
                        f'of {round(float(fs), 3)}.')
            msg += ' Your jobs must wait in the queue until they accumulate enough priority to run.'
        else:
            msg = (f'The "{accnt}" account holds{only_switch}{shares_accnt} of the {shares_total} shares '
                   f'on {cluster_name}. This corresponds to an expected usage of {shares_accnt}/{shares_total} = {pct_fmt}% '
                   f'when the cluster is fully utilized.')
            if inverse_levelfs > 1 and cluster_name == "Della":
                msg += (f' However, "{accnt}" is currently over-served by a factor of {inverse_levelfs}.')
            elif inverse_levelfs > 1:
                msg += (f' However, "{accnt}" is currently '
                   f'over-served by a factor of {inverse_levelfs}, resulting in your low fairshare value '
                   f'of {round(float(fs), 3)}.')
            msg += ' Your jobs must wait in the queue until they accumulate enough priority to run.'
        wrapper = textwrap.TextWrapper(width=c.WIDTH)
        if cluster_name != "Stellar" or args.expert:
            print(wrapper.fill(msg))

        if args.concise:
            print()
            print("The table below (\u2193) shows the accounts sorted by LevelFS which is normalized")
            print("Shares divided by normalized Usage:\n")
            accounts_to_color = tuple([p.split()[0] for p in path_skip[:-1]])
            fields_acc = ("Account", "Shares", "Usage", "LevelFS", "ActiveUsers")
            table = mytree.get_descendants_table(node_id=node_id_top_level,
                                                 decimals=1,
                                                 sort_by="LevelFS",
                                                 user_to_color=args.user,
                                                 accounts_to_color=accounts_to_color,
                                                 show_zero_usage=args.show_zero_usage,
                                                 output_width=c.WIDTH,
                                                 fields=fields_acc)
            print(table)

        if not args.concise:
            # TODO also pass path to the func below and modify it (same for concise)
            node_id_top_level = mytree.get_top_level_node_id(path,
                                                             c.SKIP_ROOT_ACCOUNTS,
                                                             args.skip_accounts)
            if node_id_top_level in path:
                idx = path.index(node_id_top_level)
                path_skip = path[idx:]
            accounts_to_color = tuple([p.split()[0] for p in path_skip[:-1]])
            msg = ("The tables below (\u2193) show the hierarchy of accounts. Each "
                   "table is sorted by LevelFS which is normalized Shares divided "
                   "by normalized Usage. Slurm sorts accounts by LevelFS before "
                   "assigning Fairshare values to the individual users. Higher "
                   "LevelFS is better for job priority.")
            wrapper = textwrap.TextWrapper(width=c.WIDTH)
            print()
            print(wrapper.fill(msg))
            print()
            for i, nid in enumerate(path_skip[:-1]):
                #level2 = f"{term.bold}{term.blue}{nid.split()[0]}{term.normal}"
                level2 = nid.split()[0]
                show_zero_usage_local = True if i == 0 else args.show_zero_usage
                table = mytree.get_descendants_table(node_id=nid,
                                                     decimals=1,
                                                     tabbing=i,
                                                     vertical_line=True,
                                                     accounts_to_color=accounts_to_color,
                                                     show_zero_usage=show_zero_usage_local,
                                                     output_width=c.WIDTH,
                                                     user_to_color=args.user)
                if (nid != path_skip[-2] and path_skip[i + 1].split()[0] not in table) or \
                   (nid == path_skip[-2] and args.user not in table):
                    # account/user was excluded from table so try again showing zero usage
                    table = mytree.get_descendants_table(node_id=nid,
                                                         decimals=1,
                                                         tabbing=i,
                                                         vertical_line=True,
                                                         accounts_to_color=accounts_to_color,
                                                         show_zero_usage=True,
                                                         output_width=c.WIDTH,
                                                         user_to_color=args.user)
                print(level2)
                print(table, end="")
                if i < len(path_skip) - 2:
                    print(f"{' ' * 5 * (i - 0)}│")
                    print(f"{' ' * 5 * (i - 0)}└────", end="")

            #j = SingleJobBreakdown(args.user, fs)
            """
            j.get_job_data()
            j.parse()
            #if j.job_dict:
                #print(j.job_dict)
                #j.explain()
            j.explain()
            """

        if args.only is None and mytree.num_accounts > 1 and \
           num_accounts_shown + 1 < mytree.num_accounts:
            print("\n\n")
            print(title_with_bars("  N E X T    A C C O U N T  "))

    msg = ("Fairshare is one of multiple factors that determine the priority "
           "of a job. To learn more about job priority, queue times, and "
           "cluster shares, please see this KB page:")
    if not args.concise:
        print()
    print()
    print(textwrap.fill(msg, width=c.WIDTH))
    print()
    print(f"   {c.MORE_INFO_URL}\n")
