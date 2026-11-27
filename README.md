<p align="center">
  <a href="https://github.com/lupaxa-gh-toolbox">
    <img src="https://raw.githubusercontent.com/the-lupaxa-project/brand-assets/master/logos/organisations/gh-toolbox/readme-logo.png" alt="The Lupaxa Project: GitHub Toolbox" />
  </a>
</p>

<h1 align="center">GitHub Billing</h1>

Report which GitHub organisations are about to cost money. The library reads a local organisation list, asks GitHub what is metered, and the CLI prints one table.

## Install

```bash
pip install -e ".[dev]"
```

## Configuration

The CLI reads `~/.config/github-billing/organisations.yml`. `GITHUB_BILLING_CONFIG` or `--config` points at another file. Each entry is an organisation login, or a mapping with a `name` key.

```yaml
organisations:
  - example-org
  - name: the-lupaxa-project-private
```

Authentication is `GITHUB_TOKEN`, then `GH_TOKEN`, then `gh auth token`.

## Usage

```bash
github-billing
github-billing --detailed
github-billing --all
github-billing --plans
```

The table lists recorded usage with a net charge, Secret Protection and Code Security active committers,
private repositories that still have those products enabled, Copilot seats, a GitHub Team or Enterprise subscription,
and a security configuration that is enforced or attached to repositories.
The Source column uses the product name, so GitHub Advanced Security is shown instead of `ghas`.
A usage row for Secret Protection, Code Security, or Copilot says **Off, outstanding bill**
when the switch is off and this period still has a charge, and **On** when it is still enabled.
Nothing further is added after that outstanding bill.
Other meters, such as Actions minutes, use this month's summary.
The amount is the gross charge minus included usage.
A meter that included usage covers completely is omitted.
A meter that is only partly included names that offset.
`--detailed` keeps that covered bill and replaces Amount with Gross, Discount, and Net.
`--all` also lists every billable product at $0.00, including a meter with no charge and a product that was not used this month.
`--plans` lists each organisation with the plan and seat count GitHub reports now. It does not print the cost table.
Organisations are checked together, and a progress bar on the terminal shows how many are finished.
A public repository with secret scanning is omitted.
An unused unenforced configuration is omitted.

Amounts for Secret Protection and Code Security are GitHub list prices of $19 and $30 per active committer per month.
Recorded rows use this month's net amount, after included usage.

> **Note:** A successful report exits 0 even when the table has costs. The command exits non-zero when the config or GitHub cannot be read.

<a href="https://github.com/the-lupaxa-project">
  <img src="https://raw.githubusercontent.com/the-lupaxa-project/brand-assets/master/logos/components/footer-for-child-orgs.svg" alt="The Lupaxa Project Footer" width="100%" />
</a>
