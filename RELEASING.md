Releasing
=========

0. Make sure you've merged all the pull requests you care to include in this release, and start from an up-to-date `master` branch.

    ```
    git switch master
    git pull
    ```

1. On a new branch, use `bump-my-version` (installed by `uv sync`) to increment the version number in `pyproject.toml` and `uv.lock`. This makes a commit.

    ```
    git switch -c release-X.Y.Z
    uv run bump-my-version bump minor
    ```

2. Push the branch, open a pull request, and merge it once CI passes. `master` only accepts changes through pull requests.

    ```
    git push -u origin release-X.Y.Z
    gh pr create --fill
    ```

3. Create a GitHub release for the new version from `master`. This creates the tag, and publishing the release triggers the GitHub Action that uploads the package to PyPI.

    ```
    git switch master
    git pull
    gh release create v$(uv version --short) --target master --generate-notes
    ```

4. Check that the "Upload Python Package" action passed and that the new version is on [PyPI](https://pypi.org/project/esridump/).
