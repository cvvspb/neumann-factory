# Django slugify

Make django.utils.text.slugify() strip dashes and underscores
Description
	 
		(last modified by Elinaldo do Nascimento Monteiro)
	 
Bug generation slug
Example:
from django.utils import text
text.slugify("___This is a test ---")
output: ___this-is-a-test-
Improvement after correction
from django.utils import text
text.slugify("___This is a test ---")
output: this-is-a-test

Leading and trailing dashes and underscores should be stripped. Preserve the existing behavior of separators inside a slug.
