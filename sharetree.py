"""Assume 'sponsor (user)' is unique over the tree. Will get conflicts otherwise.
   Same is true with 'association (--)'. Could use uid to resolve the first issue.

   mypy is used for static type checking. This explains the appearance of
   comments such as:

       # type: ignore[return-value]

"""

import re
import subprocess
import textwrap

from treelib import Node as TreeLibNode
from treelib import Tree
from treelib.exceptions import DuplicatedNodeIdError

import config as c

try:
    from blessed import Terminal
    blessed_is_available = True
except ModuleNotFoundError:
    blessed_is_available = False



class TreeNode:

    """Represents a single node (Account or User) in the sshare hierarchy."""
    def __init__(self,
                 account: str,
                 user: str,
                 raw_shares: str,
                 norm_shares: str,
                 raw_usage: str,
                 effectv_usage: str,
                 fair_share: str,
                 level_fs: str) -> None:
        self.account = account
        self.user = user
        self.raw_shares = raw_shares
        self.norm_shares = norm_shares
        self.raw_usage = raw_usage
        self.effectv_usage = effectv_usage
        self.fair_share = fair_share
        self.level_fs = level_fs

    def __str__(self) -> str:
        return (f"account: {self.account}, user: {self.user}, raw shares: {self.raw_shares}, "
                f"effective usage: {self.effectv_usage}, fs: {self.fair_share}")




class ShareTreeError(Exception):
    pass




class ShareTree:

    """Leading spaces are used to determine the level of each account or user.

       Slurm account names are unique across the accounting hierarchy. This
       is useful for working with subtrees."""

    def __init__(self) -> None:
        """Create a tree instance and initialize num_accounts which tracks the
           number of accounts for the user."""
        self.lines: list[str] = []
        self.tree = Tree()
        self.root_to_user_paths: list[list[str]] = []
        self.num_accounts = 0
        self.rawshares_parent = 0


    def get_raw_data(self, text: str | None = None) -> None:
        """Get the data from either sacct or a string to build the tree. The
           string makes it possible to test the code."""
        if text:
            self.lines = text.splitlines()
        else:
            fmt = "Account,User,RawShares,NormShares,RawUsage,EffectvUsage,FairShare,LevelFS"
            cmd = ["sshare", "-a", "-l", "-n", "-o", fmt]
            output = subprocess.run(cmd,
                                    stdout=subprocess.PIPE,
                                    encoding="utf8",
                                    check=True,
                                    text=True,
                                    shell=False,
                                    timeout=30)
            self.lines = output.stdout.splitlines()


    def parse(self, netid: str, verbose: bool = False) -> None:
        """Build the tree by parsing the sshare output line by line."""
        parent_at_level = {-1: "root (--)"}
        current_parent = "root (--)"
        for line in self.lines:
            if not line.strip():
                continue
            level = len(line) - len(line.lstrip())
            items = line.split()

            # root node
            if len(items) == 4:
                items.insert(1, "--")
                items.insert(2, "--")
                items.insert(6, "--")
                items.insert(7, "--")
                self.tree.create_node(tag="ROOT",
                                      identifier="root (--)",
                                      data=TreeNode(*items))
                parent_at_level[level] = "root (--)"
                continue

            account = items[0]
            user = items[1]
            identifier = f"{account} ({user})"

            parent_level = max([lvl
                                for lvl in parent_at_level
                                if lvl < level],
                               default=-1)
            current_parent = parent_at_level[parent_level]

            if len(items) == 8:
                # user level
                self.tree.create_node(tag=account,
                                      identifier=identifier,
                                      parent=current_parent,
                                      data=TreeNode(*items))
                if netid == user:
                    path = list(self.tree.rsearch(identifier))
                    path.reverse()
                    self.root_to_user_paths.append(path)
                    self.num_accounts += 1
            elif len(items) == 7 and "parent" in line:
                # This branch is for a user level line where RawShares is
                # listed as parent and LevelFS is absent. Below is an example:
                #
                # Account User RawShares NormShares RawUsage EffectvUsage FairShare LevelFS
                # cses    bill parent    0.000000   0        0.000000     0.022052
                #
                # The sshare source code indicates that LevelFS is infinity in
                # this case. The RawShares is undefined. For simplicity, it is set
                # to 1 with a warning statement.
                if verbose:
                    j = " ".join(items)
                    print(f"Special user: using RawShares=1, LevelFS=inf ({j})")
                items[2] = "1"       # raw_shares
                items.append("inf")  # level_fs
                identifier = f"{account} ({items[1]})"
                self.tree.create_node(tag=account,
                                      identifier=identifier,
                                      parent=current_parent,
                                      data=TreeNode(*items))
                if netid == user:
                    path = list(self.tree.rsearch(identifier))
                    path.reverse()
                    self.root_to_user_paths.append(path)
                    self.num_accounts += 1
            elif len(items) == 5 and "parent" in line:
                # non-user association with RawShares equals "parent"
                items.insert(1, "--")
                items.insert(6, "--")
                # assign LevelFS from parent
                items.insert(7, self.tree[current_parent].data.level_fs)
                # assign RawShares from parent
                items[2] = self.tree[current_parent].data.raw_shares
                identifier = f"{account} ({items[1]})"
                self.tree.create_node(tag=account,
                                      identifier=identifier,
                                      parent=current_parent,
                                      data=TreeNode(*items))
                parent_at_level[level] = identifier
                self.rawshares_parent += 1
            elif len(items) == 6:
                # non-user association
                items.insert(1, "--")
                items.insert(6, "--")
                identifier = f"{account} ({items[1]})"
                try:
                    self.tree.create_node(tag=account,
                                          identifier=identifier,
                                          parent=current_parent,
                                          data=TreeNode(*items))
                except DuplicatedNodeIdError as e:
                    msg = f"Node '{identifier}' already exists (Details: {e})."
                    raise ShareTreeError(msg) from e
                else:
                    parent_at_level[level] = identifier
            else:
                msg = f"ERROR: row found with {len(items)} items ({line})"
                raise ValueError(msg)


    def print_tree(self) -> str:
        """Return the tree as a string by creating a new tree with the desired
           formatting."""
        if len(self.tree) == 0:
            return "INFO: The tree is empty."
        new_tree = Tree()
        for node in self.tree.all_nodes_itr():
            parent_node = self.tree.parent(node.identifier)
            if node.data.user == "--":
                tag = node.tag
            else:
                tag = f"{node.data.user}*"
            new_tree.create_node(tag, node.identifier, parent=parent_node)
        return new_tree.show(stdout=False)


    def analyze(self) -> str:
        """Return properties of the tree."""
        if len(self.tree) == 0:
            return "INFO: The tree is empty."
        s = "Tree Properties\n===============\n"
        s += f"Root node: {self.tree.root}\n"
        s += f"Level 1 nodes: {[item.identifier for item in self.tree.children('root (--)')]}\n"
        s += f"Tree size: {self.tree.size()}\n"
        s += f"Leaves count: {len(self.tree.leaves())}\n"
        s += f"Tree depth: {self.tree.depth()}\n"
        s += f"Is total (--) in tree? {'total (--)' in self.tree}\n"
        s += f'root-to-user paths: {self.root_to_user_paths}\n\n'
        return s


    def remove_root_user(self, verbose: bool = False) -> None:
        """Remove the root user from the tree if it exists and if its
           usage is zero. While the root account is required, the root
           user is not. If the root user is not used then for simplicity
           it makes sense to remove it."""
        root_user_id = "root (root)"
        if root_user_id in self.tree and \
           self.tree[root_user_id].data.raw_usage == "0":
            _ = self.tree.remove_node(root_user_id)
            if verbose:
                print("INFO: root user removed")


    @staticmethod
    def add_proportions(values: list[str], decimals: int = 0) -> list[str]:
        """Add the proportion of each value in parentheses."""
        if values == []:
            return []
        int_values = [int(v) for v in values]
        total = sum(int_values)
        if total == 0:
            proportions = ["(--)"] * len(int_values)
        else:
            proportions = [f"({v / total:.{decimals}%})" for v in int_values]
        width_pro = max(len(p) for p in proportions)
        return [f"{v} {p:>{width_pro}}" for v, p in zip(int_values, proportions)]


    def number_of_active_users(self, node_id: str) -> str:
        """Return the number of users with usage greater than zero in the
           descendant nodes of the specified parent node."""
        num_active_users = 0
        for leaf in self.tree.leaves(node_id):
            if "(--)" not in leaf.identifier and int(leaf.data.raw_usage) > 0:
                num_active_users += 1
        return str(num_active_users)


    def min_max_fairshare(self, descendant: TreeLibNode) -> tuple[str, str]:
        """Return tuple of min and max fairshare values of the leaves of the
           subtree of the specified node (descendant)."""
        if descendant.is_leaf():
            return ("   --", "   --")
        nodes = self.tree.leaves(descendant.identifier)
        values = [float(node.data.fair_share)
                  for node in nodes
                  if node.data.fair_share != "--"]
        if not values:
            return ("--", "--")
        minimum = self.format_fairshare(min(values))
        maximum = self.format_fairshare(max(values))
        return (minimum, maximum)


    @staticmethod
    def column_width(name: str,
                     values: list[str],
                     show_zero_usage: bool = True) -> tuple[str, int]:
        """Return a tuple of the column width and padded column name."""
        name_width = len(name)
        if name == "LevelFS" and not show_zero_usage:
            values = [value.replace("infinity", "") for value in values]
        values_width = max(map(len, values))
        if values_width <= name_width:
            return (name, name_width)
        num_spaces = (values_width - name_width) // 2
        name_padded = f"{name}{' ' * num_spaces}"
        return (name_padded, values_width)


    @staticmethod
    def create_table(columns: dict[str, list[str]],
                     show_zero_usage: bool = False,
                     vertical_line: bool = False,
                     indent: str = "",
                     accounts_to_color: tuple[str, ...] = (),
                     user_to_color: str = "",
                     caption: str = "") -> str:
        """Note that get width of index but that could change since number of
           users with zero Usage not known."""
        if not columns:
            return ""
        ### START HACK ###
        import utilities
        if utilities.get_cluster_name().startswith("della"):
            if "Fairshare" in columns:
                columns = {
                           ("Fairshare*" if k == "Fairshare" else k): v
                            for k, v in columns.items()
                          }
        ### END   HACK ###
        term = Terminal()
        num_columns = len(columns)
        names = [""]
        first_column_length = len(next(iter(columns.values())))
        widths = [len(str(first_column_length))]

        index_usage = None
        index_account = None
        index_user = None
        for i, (name, values) in enumerate(columns.items()):
            n, w = ShareTree.column_width(name, values, show_zero_usage)
            names.append(n)
            widths.append(w)
            if name == "Usage":
                index_usage = i
            elif name == "Account":
                index_account = i
            elif name == "User":
                index_user = i
        sp = " " * 3
        lines = []

        vline = f"{indent}│ " if vertical_line else ""
        header_cells = [f"{vline}{names[0]:>{widths[0]}}"]
        header_cells.extend(f"{n:>{w}}" for n, w in zip(names[1:], widths[1:]))
        lines.append(sp.join(header_cells))

        total_dash_width = sum(widths[1:]) + (num_columns - 1) * len(sp)
        lines.append(f"{vline}{' ' * widths[0]}{sp}{'─' * total_dash_width}")

        row_index = 1
        for vals in zip(*columns.values()):
            if not show_zero_usage and index_usage is not None:
                usage_val = vals[index_usage]
                if usage_val == "0" or usage_val.startswith("0 "):
                    continue
            pre, post = "", ""
            if user_to_color or accounts_to_color:
                if index_account is not None and vals[index_account] in accounts_to_color:
                    pre = f"{term.bold}{term.blue}"
                    post = f"{term.normal}"
                if index_user is not None and vals[index_user] == user_to_color:
                    pre = f"{term.bold}{term.blue}"
                    post = f"{term.normal}"
            row_cells = [f"{row_index:>{widths[0]}}"]
            row_cells.extend(f"{val:>{widths[j+1]}}" for j, val in enumerate(vals))
            row_str = sp.join(row_cells)
            lines.append(f"{vline}{pre}{row_str}{post}")
            row_index += 1
        if caption:
            lines.append(f"{vline}")
            for cap in caption.split("\n"):
                lines.append(f"{vline}  {cap}")
        return "\n".join(lines) + "\n"


    def get_descendants_table(self,
                              node_id: str,
                              sort_by: str = "LevelFS",
                              decimals: int = 0,
                              tabbing: int = 0,
                              vertical_line = False,
                              args_account: str | None = None,
                              accounts_to_color: tuple[str, ...] = (),
                              user_to_color: str = "",
                              group_by_account: bool = False,
                              show_zero_usage: bool = False,
                              user_as_account: bool = False,
                              output_width: int = 80,
                              fields: tuple[str, ...] = ()) -> str:
        """Return a data table of the children or all descendants (if -A option
           is used) of the specified parent node.

           It is okay to sort by RawShares since 'parent' has been replaced by
           the parent value."""
        if self.tree[node_id].is_leaf():
            return f'No table since "{node_id.split()[0]}" has no descendants.'

        rows = []
        if args_account is not None:
            if group_by_account:
                if not all(ch.is_leaf() for ch in self.tree.children(node_id)):
                    descendants = self.tree.children(node_id)
                else:
                    msg = (f"There are no accounts under {args_account!r} to"
                           " aggregate so the -g flag or\n--group-by-account is invalid.")
                    return msg
            else:
                descendants = [leaf
                               for leaf in self.tree.leaves(node_id)
                               if "(--)" not in leaf.identifier]
                #descendants = [leaf
                #               for leaf in self.tree.leaves(node_id)]
        else:
            descendants = self.tree.children(node_id)

        if not descendants:
            return f'No table since "{node_id.split()[0]}" has no descendants.'

        for desc in descendants:
            num_active_users = self.number_of_active_users(desc.identifier)
            min_fs, max_fs = self.min_max_fairshare(desc)
            rows.append([desc.data.account,
                         desc.data.user,
                         int(desc.data.raw_shares),
                         int(desc.data.raw_usage),
                         desc.data.fair_share,
                         float(desc.data.level_fs),
                         num_active_users,
                         f"[{min_fs}, {max_fs}]"])
        if sort_by == "LevelFS":
            rows.sort(key=lambda x: x[5], reverse=True)
        elif sort_by == "Usage":
            rows.sort(key=lambda x: x[3], reverse=True)
        elif sort_by == "RawShares":
            rows.sort(key=lambda x: x[2], reverse=True)
        else:
            raise ValueError(f"Invalid sort_by value: {sort_by!r}.")

        account = []
        user = []
        shares = []
        usage = []
        fair = []
        lfs = []
        users = []
        minmax = []
        for row in rows:
            ac, ur, sh, us, fr, lf, ct, mnmx = row
            account.append(ac)
            user.append(ur)
            shares.append(str(sh))
            usage.append(str(us))
            fair.append(self.format_fairshare(fr))
            lfs.append(lf)
            users.append(ct)
            minmax.append(mnmx)

        #if len(set(shares)) > 1:
        shares = self.add_proportions(shares, decimals=decimals)
        usage_props = self.add_proportions(usage, decimals=decimals)
        #users_props = self.add_proportions(users, decimals=decimals)

        all_users = bool(all(ch.is_leaf() and "(--)" not in ch.identifier
                         for ch in self.tree.children(node_id)))
        if show_zero_usage:
            all_accounts = bool(all("(--)" in ch.identifier
                                for ch in self.tree.children(node_id)))
        else:
            all_accounts = bool(all("(--)" in ch.identifier or
                                    ("(--)" not in ch.identifier and ch.data.raw_usage == "0")
                                for ch in self.tree.children(node_id)))
        mixed = False
        num_leaves = sum([ch.is_leaf() for ch in self.tree.children(node_id)])
        if num_leaves > 0 and num_leaves < len(self.tree.children(node_id)) and \
           not all_users and not all_accounts:
            mixed = True

        tb = " " * 5 * tabbing
        if fields == ("Account", "Shares", "ActiveUsers") and sort_by == "RawShares":
            # shares
            if user_as_account:
                account = [f"{usr} (user)" if usr != "--" else acc for acc, usr in zip(account, user)]
            columns = {"Account": account,
                       "Shares": shares,
                       "ActiveUsers": users}
            table = self.create_table(columns,
                                      show_zero_usage=show_zero_usage,
                                      accounts_to_color=accounts_to_color)
            return table
        elif args_account is not None and not group_by_account:
            # myshare -A <account>
            lfs_fmt = self.format_levelfs_list(lfs, padding=False)
            columns = {"User": user,
                       "Account": account,
                       "Usage": usage_props,
                       "LevelFS": lfs_fmt,
                       "Fairshare": fair}
            table = self.create_table(columns,
                                      show_zero_usage=show_zero_usage,
                                      user_to_color=user_to_color)
            return table
        elif all_users:
            lfs_fmt = self.format_levelfs_list(lfs, padding=True)
            columns = {"User": user,
                       "Usage": usage_props,
                       "LevelFS": lfs_fmt,
                       "Fairshare": fair}
            caption_raw = ("Users in the same low-level account have "
                           "essentially the same Fairshare value.")
            caption = textwrap.TextWrapper(width=output_width).fill(caption_raw)
            table = self.create_table(columns,
                                      show_zero_usage=show_zero_usage,
                                      vertical_line=True,
                                      indent=tb,
                                      user_to_color=user_to_color,
                                      caption=caption)
            return table
        elif mixed:
            #account = ["--" if usr != "--" else acc for acc, usr in zip(account, user)]
            mxd = [nx if usr == "--" else fs for usr, fs, nx in zip(user, fair, minmax)]
            lfs_fmt = self.format_levelfs_list(lfs, padding=True)
            columns = {"Account": account,
                       "User": user,
                       "Shares": shares,
                       "Usage": usage_props,
                       "LevelFS": lfs_fmt,
                       "Fairshare": mxd,
                       "ActiveUsers": users}
            if args_account:
                caption = ""
            else:
                caption_raw = ("This level of the sshare tree contains accounts and users.")
                caption = textwrap.TextWrapper(width=output_width).fill(caption_raw)
            accounts_to_color = tuple(accounts_to_color[-1])
            accounts_to_color = ()
            table = self.create_table(columns,
                                      show_zero_usage=show_zero_usage,
                                      vertical_line=vertical_line,
                                      indent=tb,
                                      user_to_color=user_to_color,
                                      accounts_to_color=accounts_to_color,
                                      caption=caption)
            return table
        else:
            padding = not (args_account is not None and group_by_account)
            lfs_fmt = self.format_levelfs_list(lfs, padding=padding)
            columns = {"Account": account,
                       "Shares": shares,
                       "Usage": usage_props,
                       "LevelFS": lfs_fmt,
                       "Fairshare": minmax,
                       "ActiveUsers": users}
            up = "\u2191"
            if args_account:
                caption = ""
            else:
                caption_raw = (f"In the table above ({up}), the minimum and maximum Fairshare "
                               "values of the users within each account are shown. "
                               "Fairshare values are assigned in segments. The users "
                               "within the account with the highest LevelFS are "
                               "assigned the highest Fairshare values. The higher your "
                               "Fairshare, the shorter your queue time.")
                caption = textwrap.TextWrapper(width=output_width).fill(caption_raw)
            table = self.create_table(columns,
                                      show_zero_usage=show_zero_usage,
                                      vertical_line=vertical_line,
                                      indent=tb,
                                      accounts_to_color=accounts_to_color,
                                      caption=caption)
            return table


    @staticmethod
    def format_percentile(n: int) -> str:
        """Converts a percentile integer (0-100) to its ordinal string
           representation."""
        if not (0 <= n <= 100):
            raise ValueError("Percentile must be between 0 and 100.")
        if 11 <= n % 100 <= 13:
            return f"{n}th"
        last_digit = n % 10
        if last_digit == 1:
            return f"{n}st"
        elif last_digit == 2:
            return f"{n}nd"
        elif last_digit == 3:
            return f"{n}rd"
        else:
            return f"{n}th"


    def fairshare_rank(self, fs: str) -> tuple[str, str, str]:
        """Estimate the rank of the user. One could determine it exactly but
           not so important. Note that the total number of users is used
           instead of the active number of users (where usage > 0)."""
        # TODO: maybe this only applies under total (--) since root (root)
        # it also includes pli but that is expected
        total_users = sum(1 for leaf in self.tree.leaves() if "(--)" not in leaf.identifier)
        if total_users == 0:
            return ("0 of 0", "0", "bottom")
        raw_rank = round(total_users * (1 - float(fs)))
        rank = max(1, min(total_users, raw_rank))
        pct = 100 if rank == 1 else round(100 * (1 - rank / total_users))
        direction = "top" if pct >= 50 else "bottom"
        pct_fmt = ShareTree.format_percentile(pct)
        return (f"{rank} of {total_users}", pct_fmt, direction)


    @staticmethod
    def share_as_percentage(shares: int, total: int) -> int | float:
        """Return a formatted version of the percentage of raw shares of the
           department."""
        pct = 100 * shares / total
        if pct < 0.5:
            return round(pct, 5)
        return round(pct)


    def get_top_level_node_id(self,
                              path: list[str],
                              sr_accounts: tuple[str, ...],
                              skip: str) -> str:
        """Given a path and a list of accounts that should skip root, return
           the node_id of the appropriate top-level account. The skip
           parameter is a comma-separated list of accounts to skip. If
           set then this overrides SKIP_ROOT_ACCOUNTS in config.py. If
           skip is set to an empty string then no accounts are skipped."""
        if skip:
            for sr_account in skip.split(","):
               for nid in path:
                  if f"{sr_account} (--)" == nid:
                      return nid
        elif sr_accounts and skip is None:
            for sr_account in sr_accounts:
               for nid in path:
                  if f"{sr_account} (--)" == nid:
                      return nid
        return self.tree.root  # type: ignore[return-value]


    def get_total_shares(self, node_id: str) -> int:
        """Return the total shares of the children of the specified parent node.
           Shares that are non-integers are skipped. The children may be either
           accounts or users."""
        total = 0
        for child in self.tree.children(node_id):
            if child.data.raw_shares.isdigit():
                total += int(child.data.raw_shares)
        return total


    def get_top_level_shares(self,
                             node_id_top_level: str,
                             path: list[str]) -> str:
        """Return information about the shares of the top-level account. The
           node_id_top_level is guaranteed to be in path."""
        total = self.get_total_shares(node_id_top_level)
        one_level_down_idx = path.index(node_id_top_level) + 1
        one_level_down_nid = path[one_level_down_idx]
        one_level_down_shares = self.tree[one_level_down_nid].data.raw_shares
        one_level_down_account = one_level_down_nid.split()[0]
        pct = self.share_as_percentage(int(one_level_down_shares), total)
        return f"{one_level_down_account}: {one_level_down_shares}/{total} or {pct}%"


    def get_levelfs_rank(self, node_id: str) -> str:
        """Return the rank of the LevelFS values at the level of the specified
           node."""
        target_fs_raw = self.tree[node_id].data.level_fs  # type: ignore[union-attr]
        siblings = self.tree.siblings(node_id)
        total_nodes = 1 + len(siblings)
        if target_fs_raw == "inf":
            return f"1/{total_nodes}"
        target_val = float(target_fs_raw)
        rank = 1
        for sibling in siblings:
            sib_fs_raw = sibling.data.level_fs
            sib_val = float('inf') if sib_fs_raw == "inf" else float(sib_fs_raw)
            if sib_val > target_val:
                rank += 1
        return f"{rank}/{total_nodes}"


    @staticmethod
    def format_levelfs(lfs: float, padding: bool = False) -> str:
        """Format a LevelFS value for display."""
        if lfs == float("inf"):
            val, pad = "infinity", "    "
        elif lfs > 99_999_999:
            val, pad = f"{lfs:.2e}", "    "
        elif lfs >= 2.5:
            val, pad = f"{lfs:.0f}", "    "
        elif lfs >= 0.95 or lfs >= 0.095:
            val, pad = f"{lfs:.1f}", "  "
        elif lfs >= 0.0095:
            val, pad = f"{lfs:.2f}", " "
        elif lfs >= 0.00095:
            val, pad = f"{lfs:.3f}", ""
        elif lfs > 0:
            val, pad = f"{lfs:.2e}", "   "
        else:
            val, pad = "0", "    "
        return f"{val}{pad}" if padding else val


    @staticmethod
    def format_levelfs_list(lfs_list: list[float],
                            padding: bool = False) -> list[str]:
        """Return a list of formatted LevelFS values."""
        return [ShareTree.format_levelfs(x, padding) for x in lfs_list]


    def draw_subtree(self,
                     node_id_top_level: str,
                     path: list[str],
                     netid: str,
                     details: bool=True) -> None:
        """Draw the subtree from root to the last node_id in path."""
        tree = Tree()
        tree.create_node(tag=path[0].split()[0], identifier=path[0])
        parent = path[0]
        term = Terminal()
        user_bold = f"{term.bold}{netid}{term.normal}"
        tls = self.get_top_level_shares(node_id_top_level, path)
        one_level_down_idx = path.index(node_id_top_level) + 1
        one_level_down_nid = path[one_level_down_idx]
        for i, p in enumerate(path[1:]):
            if p == one_level_down_nid:
                tag = f"{p.split()[0]}"
                if details:
                    rank = self.get_levelfs_rank(p)
                    lfs = self.format_levelfs(float(self.tree[p].data.level_fs), padding=False)
                    tag += f" (LevelFS: {lfs}, LevelFS Rank: {rank}, Shares: {tls.split()[1]})"
                tree.create_node(tag=tag, identifier=p, parent=parent)
            elif p.endswith(f" ({netid})"):
                tree.create_node(tag=user_bold, identifier=p, parent=parent)
            else:
                tree.create_node(tag=f"{p.split()[0]}", identifier=p, parent=parent)
            parent = p
        tree.show()


    @staticmethod
    def colorize(txt: str | float, style: str="normal", color: str="black") -> str:
        term = Terminal()
        if not blessed_is_available:
            return str(txt)
        if not isinstance(txt, str):
            txt = str(txt)
        if color == "red":
            txt = f"{term.red}{txt}"
        elif color == "green":
            txt = f"{term.green}{txt}"
        if style == "bold":
            txt = f"{term.bold}{txt}"
        return f"{txt}{term.normal}"


    @staticmethod
    def format_fairshare_line(fs: str) -> str:
        """Format and colorize the fairshare value."""
        fs_str = f"{float(fs):{f'.{c.FAIRSHARE_DIGITS}f'}}"
        padding = " " * ((c.WIDTH - len(fs_str) - len("Fairshare: ")) // 2)
        if float(fs) >= 0.75:
            color = "green"
        elif float(fs) <= 0.28:
            color = "red"
        else:
            color = "black"
        fs_color = ShareTree.colorize(fs_str, style="bold", color=color)
        import utilities
        if utilities.get_cluster_name().startswith("della"):
            label = ShareTree.colorize("Fairshare*:", style="bold", color="black")
        else:
            label = ShareTree.colorize("Fairshare:", style="bold", color="black")
        return f"{padding}{label} {fs_color}"


    @staticmethod
    def format_fairshare(fs: float | str) -> str:
        """Return fairshare value with appropriate precision."""
        if fs == "--":
            return fs
        return f"{float(fs):{f'.{c.FAIRSHARE_DIGITS}f'}}"


    def explain(self, fs_str: str) -> str:
        """Return an explain of the fairshare of the user and what they can
           expect for queue times."""
        rank, pct, direction = self.fairshare_rank(fs_str)
        wrapper = textwrap.TextWrapper(width=c.WIDTH)
        fs = float(fs_str)
        if fs > 0.75:
            msg = ("Good news! Your fairshare "
                   f"rank is {rank} users which puts you in the {direction} {pct} percentile. "
                   "You should expect relatively short queue times for small to intermediate size jobs.")
        elif fs > 0.5:
            msg = (f"Your fairshare rank is {rank} users which puts you in the {direction} {pct} "
                   "percentile. You should expect queue times of moderate length.")
        elif fs > 0.25:
            msg = (f"Your fairshare "
                   f"rank is {rank} users which puts you in the {direction} {pct} percentile. You should expect "
                   "long queue times.")
        else:
            msg = (f"Bad news! Your fairshare "
                   f"rank is {rank} users which puts you in the {direction} {pct} percentile. You should expect "
                   "long queue times.")
        return wrapper.fill(msg)


    @staticmethod
    def get_truncated_table(table: str) -> str:
        """Return a string containing the truncated table. The purpose of this
           method is to ignore items in long tables which generate a lot of
           output and require the user to scroll. Alternatives would be to use
           a pager or output the table in reverse order so that the users with
           the highest usage are at the bottom."""
        rows = table.splitlines()
        if len(rows) < c.NUM_ROWS_TABLE_TRUNCATION + 2:
            return table
        trun_row = rows[c.NUM_ROWS_TABLE_TRUNCATION - 1]
        indices = [column.end() - 1 for column in re.finditer(r"\S+", trun_row)]
        chars = list(" " * len(trun_row))
        for i in indices:
            chars[i] = "\u22EE"
        return f"{'\n'.join(rows[:c.NUM_ROWS_TABLE_TRUNCATION])}\n" + \
               f"{''.join(chars)}\n" + \
               f"{rows[-1]}\n"


    @staticmethod
    def print_account_table(table: str,
                            account: str,
                            group_by_account: bool = False,
                            show_all_rows: bool = True,
                            show_zero_usage: bool = False) -> None:
        """Print the table for the specified account."""
        num_table_lines = len(table.splitlines())
        ua = "accounts" if group_by_account else "users"
        down = "\u2193"
        if "No table since" not in table and num_table_lines > 2:
            if group_by_account:
                msg = (f'\nThe table below ({down}) shows the aggregate usage of '
                       f'each account under the Slurm\naccount "{account}":\n')
                print(msg)
            else:
                msg = (f'\nAll {ua} under Slurm account "{account}" are shown '
                       f'below ({down}) sorted by Usage:\n')
                print(msg)
            if not show_all_rows:
                table_length = len(table.splitlines())
                if table_length > c.NUM_ROWS_TABLE_TRUNCATION + 2:
                    table = ShareTree.get_truncated_table(table)
            print(table)
            if not group_by_account and not show_zero_usage:
                print('Note: Users with zero "Usage" are not shown.')
        elif num_table_lines == 2 and not show_zero_usage and "There are no" not in table:
            print()
            print(table, end="")
            print(f"    No {ua} shown since all users have zero Usage")
        else:
            print()
            print(table)


    def get_valid_accounts(self,
                           skip_root_accounts: tuple[str, ...] = ()) -> list[str]:
        """Return a list of valid high-level accounts if the user supplies an
           account through the -A option that is not found in the tree."""
        accounts: list[str] = []
        in_tree = [f"{acc} (--)" in self.tree for acc in skip_root_accounts]
        if skip_root_accounts and any(in_tree):
            for sr_account in skip_root_accounts:
                node_id = f"{sr_account} (--)"
                if node_id in self.tree:
                    accounts.extend(child.data.account
                                    for child in self.tree.children(node_id)
                                    if not self.tree[child.identifier].is_leaf())
        else:
            node_id = self.tree.root  # type: ignore[assignment]
            accounts.extend(child.data.account
                            for child in self.tree.children(node_id))
        return accounts


    def invalid_account_message(self,
                                invalid_account: str,
                                valid_accounts: list[str],
                                group_by_account: bool = False,
                                output_width: int = 80) -> str:
        """Return a comma-separated list of valid accounts to be displayed if
           the user supplies an invalid account."""
        msg = f'The Slurm account "{invalid_account}" was not found in the sshare tree.'
        if not valid_accounts:
            return msg
        msg += " Below is a list of some of the valid accounts:"
        msg = textwrap.fill(msg, width=output_width)
        indent = " " * 4
        txt = textwrap.fill(", ".join(valid_accounts),
                            width=output_width,
                            initial_indent=indent,
                            subsequent_indent=indent)
        txt += "\n\nFor example:\n"
        txt += f"{indent}$ myshare -A {valid_accounts[0]}"
        txt += " -g" if group_by_account else ""
        return f"{msg}\n\n{txt}"
