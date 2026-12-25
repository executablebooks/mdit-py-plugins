Docutils example
.
:Date: 2001-08-16
:Version: 1
:Authors: - Me
          - Myself
          - I
:Indentation: Since the field marker may be quite long, the second
   and subsequent lines of the field body do not have to line up
   with the first line, but they must be indented relative to the
   field name marker, and they must line up with each other.
:Parameter i: integer
.
<dl class="field-list">
<dt>Date</dt>
<dd>
<p>2001-08-16</p>
</dd>
<dt>Version</dt>
<dd>
<p>1</p>
</dd>
<dt>Authors</dt>
<dd>
<ul>
<li>Me</li>
<li>Myself</li>
<li>I</li>
</ul>
</dd>
<dt>Indentation</dt>
<dd>
<p>Since the field marker may be quite long, the second
and subsequent lines of the field body do not have to line up
with the first line, but they must be indented relative to the
field name marker, and they must line up with each other.</p>
</dd>
<dt>Parameter i</dt>
<dd>
<p>integer</p>
</dd>
</dl>
.

Body alignment:
.
:no body:

:single line: content
:paragraph: content
  running onto new line
:body inline: paragraph 1

              paragraph 2
                
              paragraph 3

:body less: paragraph 1

    paragraph 2
                
    paragraph 3

:body on 2nd line:
  paragraph 1

  paragraph 2

:body on 3rd line:

  paragraph 1

  paragraph 2
.
<dl class="field-list">
<dt>no body</dt>
<dd></dd>
<dt>single line</dt>
<dd>
<p>content</p>
</dd>
<dt>paragraph</dt>
<dd>
<p>content
running onto new line</p>
</dd>
<dt>body inline</dt>
<dd>
<p>paragraph 1</p>
<p>paragraph 2</p>
<p>paragraph 3</p>
</dd>
<dt>body less</dt>
<dd>
<p>paragraph 1</p>
<p>paragraph 2</p>
<p>paragraph 3</p>
</dd>
<dt>body on 2nd line</dt>
<dd>
<p>paragraph 1</p>
<p>paragraph 2</p>
</dd>
<dt>body on 3rd line</dt>
<dd>
<p>paragraph 1</p>
<p>paragraph 2</p>
</dd>
</dl>
.

choose smallest indent
.
:name: a

     b

   c
.
<dl class="field-list">
<dt>name</dt>
<dd>
<p>a</p>
<p>b</p>
<p>c</p>
</dd>
</dl>
.

Empty name:
.
::
.
<p>::</p>
.

Whitespace only name:
.
: :
.
<p>: :</p>
.

Name markup:
.
:inline *markup*:
.
<dl class="field-list">
<dt>inline <em>markup</em></dt>
<dd></dd>
</dl>
.

Content paragraph markup:
.
:name: body *markup*
.
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body <em>markup</em></p>
</dd>
</dl>
.

Body list:
.
:name:
  - item 1
  - item 2
:name: - item 1
       - item 2
.
<dl class="field-list">
<dt>name</dt>
<dd>
<ul>
<li>item 1</li>
<li>item 2</li>
</ul>
</dd>
<dt>name</dt>
<dd>
<ul>
<li>item 1</li>
<li>item 2</li>
</ul>
</dd>
</dl>
.

Body code block
.
:name:
      not code
:name: body

           code
.
<dl class="field-list">
<dt>name</dt>
<dd>
<p>not code</p>
</dd>
<dt>name</dt>
<dd>
<p>body</p>
<pre><code>code
</code></pre>
</dd>
</dl>
.

Body blockquote:
.
:name:
  > item 1
  > item 2
:name: > item 1
       > item 2
.
<dl class="field-list">
<dt>name</dt>
<dd>
<blockquote>
<p>item 1
item 2</p>
</blockquote>
</dd>
<dt>name</dt>
<dd>
<blockquote>
<p>item 1
item 2</p>
</blockquote>
</dd>
</dl>
.

Body fence:
.
:name:
  ```python
  code
  ```
.
<dl class="field-list">
<dt>name</dt>
<dd>
<pre><code class="language-python">code
</code></pre>
</dd>
</dl>
.

Following blocks:
.
:name: body
- item 1
:name: body
> block quote
:name: body
```python
code
```
:name: body
    more

   more
trailing

other
.
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body</p>
</dd>
</dl>
<ul>
<li>item 1</li>
</ul>
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body</p>
</dd>
</dl>
<blockquote>
<p>block quote</p>
</blockquote>
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body</p>
</dd>
</dl>
<pre><code class="language-python">code
</code></pre>
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body
more</p>
<p>more
trailing</p>
</dd>
</dl>
<p>other</p>
.

In list:
.
- :name: body
- item 2
.
<ul>
<li>
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body</p>
</dd>
</dl>
</li>
<li>item 2</li>
</ul>
.

In blockquote:
.
> :name: body
> :name: body
>   other
> :name: body
>
>     other
> :name: body
>
>          other
.
<blockquote>
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body</p>
</dd>
<dt>name</dt>
<dd>
<p>body
other</p>
</dd>
<dt>name</dt>
<dd>
<p>body</p>
<p>other</p>
</dd>
<dt>name</dt>
<dd>
<p>body</p>
<p>other</p>
</dd>
</dl>
</blockquote>
.


Indented by 4 spaces
.
    :name: text
        indented
.
<pre><code>:name: text
    indented
</code></pre>
.

Indented by 4 spaces, DISABLE-CODEBLOCKS
.
    :name: text
        indented
.
<dl class="field-list">
<dt>name</dt>
<dd>
<p>text
indented</p>
</dd>
</dl>
.

Multiple fields in list item:
.
- :name1: body1
  :name2: body2
  :name3: body3
.
<ul>
<li>
<dl class="field-list">
<dt>name1</dt>
<dd>
<p>body1</p>
</dd>
<dt>name2</dt>
<dd>
<p>body2</p>
</dd>
<dt>name3</dt>
<dd>
<p>body3</p>
</dd>
</dl>
</li>
</ul>
.

Multiple fields in list item with body continuation:
.
- :name1: body1
      continuation
  :name2: body2
.
<ul>
<li>
<dl class="field-list">
<dt>name1</dt>
<dd>
<p>body1
continuation</p>
</dd>
<dt>name2</dt>
<dd>
<p>body2</p>
</dd>
</dl>
</li>
</ul>
.

Multiple fields in list item with multi-paragraph body:
.
- :name1: body1

      paragraph 2
  :name2: body2
.
<ul>
<li>
<dl class="field-list">
<dt>name1</dt>
<dd>
<p>body1</p>
<p>paragraph 2</p>
</dd>
<dt>name2</dt>
<dd>
<p>body2</p>
</dd>
</dl>
</li>
</ul>
.

Field list in nested list:
.
- item
  - :name1: body1
    :name2: body2
.
<ul>
<li>item
<ul>
<li>
<dl class="field-list">
<dt>name1</dt>
<dd>
<p>body1</p>
</dd>
<dt>name2</dt>
<dd>
<p>body2</p>
</dd>
</dl>
</li>
</ul>
</li>
</ul>
.

Nested field list (body on next line):
.
:outer:
  :inner1: val1
  :inner2: val2
.
<dl class="field-list">
<dt>outer</dt>
<dd>
<dl class="field-list">
<dt>inner1</dt>
<dd>
<p>val1</p>
</dd>
<dt>inner2</dt>
<dd>
<p>val2</p>
</dd>
</dl>
</dd>
</dl>
.

Nested field list (inline body):
.
:outer: :inner1: val1
        :inner2: val2
.
<dl class="field-list">
<dt>outer</dt>
<dd>
<dl class="field-list">
<dt>inner1</dt>
<dd>
<p>val1</p>
</dd>
<dt>inner2</dt>
<dd>
<p>val2</p>
</dd>
</dl>
</dd>
</dl>
.

Double nested field list:
.
:a:
  :b:
    :c: val
.
<dl class="field-list">
<dt>a</dt>
<dd>
<dl class="field-list">
<dt>b</dt>
<dd>
<dl class="field-list">
<dt>c</dt>
<dd>
<p>val</p>
</dd>
</dl>
</dd>
</dl>
</dd>
</dl>
.

Escaped colon in a field name:
.
:Input\: units: seconds
.
<dl class="field-list">
<dt>Input: units</dt>
<dd>
<p>seconds</p>
</dd>
</dl>
.

An escaped backslash before the closing colon:
.
:Path\\: root
.
<dl class="field-list">
<dt>Path\</dt>
<dd>
<p>root</p>
</dd>
</dl>
.

An escaped colon without a closing marker:
.
:unfinished\:
.
<p>:unfinished:</p>
.

A backslash at the end of an unclosed field name:
.
:name\
.
<p>:name\</p>
.

An escaped colon on a following line continues the field body:
.
:a: b
:c\: d
.
<dl class="field-list">
<dt>a</dt>
<dd>
<p>b
:c: d</p>
</dd>
</dl>
.

A body indented with a tab, holding a code block:
.
:name:
	paragraph

		code
.
<dl class="field-list">
<dt>name</dt>
<dd>
<p>paragraph</p>
<pre><code>code
</code></pre>
</dd>
</dl>
.

A field list indented with tabs in a list item:
.
1. item

	:name:
		body
.
<ol>
<li>
<p>item</p>
<dl class="field-list">
<dt>name</dt>
<dd>
<p>body</p>
</dd>
</dl>
</li>
</ol>
.
