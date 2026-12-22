## 1. Search path

- [x] 1.1 Drop the script's own folder first in the three commands and load
  only the package from the checkout.
- [x] 1.2 Isolate the guide's manual cleanup recipe.

## 2. Coverage

- [x] 2.1 Plant a stray file for every standard-library module and run each
  command and the cleanup recipe, also when Python skips the script's folder
  and with another package on `PYTHONPATH`.
