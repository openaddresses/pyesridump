Releasing
=========

0. Make sure you've merged all the pull requests you care to include in this release and that you're on an up-to-date `master` branch.

    ```
    git checkout master
    git pull
    ```

1. Use `bump-my-version` (installed by `pipenv install --dev`) to increment the version number. This makes a commit and a tag.

    ```
    pipenv run bump-my-version bump minor
    ```

2. Push the commit and the tag to GitHub.

    ```
    git push origin master --tags
    ```

3. Create a GitHub release from the new tag. Publishing the release triggers the GitHub Action that uploads the package to PyPI.

    ```
    gh release create v$(python setup.py --version) --generate-notes
    ```

4. Done!
