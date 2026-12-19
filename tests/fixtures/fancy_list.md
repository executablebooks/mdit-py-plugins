Nested legal numbering
.
1. Rights
   a) Notice
      i. Early
      ii. Late
   b) Consent
2. Duties
.
<ol>
<li>Rights
<ol type="a">
<li>Notice
<ol type="i">
<li>Early</li>
<li>Late</li>
</ol>
</li>
<li>Consent</li>
</ol>
</li>
<li>Duties</li>
</ol>
.

Roman numeral offset
.
iv. foo
v. bar
vi. baz
.
<ol type="i" start="4">
<li>foo</li>
<li>bar</li>
<li>baz</li>
</ol>
.

Hash with a Roman list inside an alphabetic list
.
a. Part
   iv) Four
   #) Five
#. Section
.
<ol type="a">
<li>Part
<ol type="i" start="4">
<li>Four</li>
<li>Five</li>
</ol>
</li>
<li>Section</li>
</ol>
.

A different delimiter starts another list
.
1. foo
2. bar
3) baz
.
<ol>
<li>foo</li>
<li>bar</li>
</ol>
<ol start="3">
<li>baz</li>
</ol>
.

Initials and uppercase period markers
.
B. Russell was an English philosopher.

I. Elba is an English actor.

I.  foo
II. bar

B.  foo
C.  bar
.
<p>B. Russell was an English philosopher.</p>
<p>I. Elba is an English actor.</p>
<ol type="I">
<li>foo</li>
<li>bar</li>
</ol>
<ol type="A" start="2">
<li>foo</li>
<li>bar</li>
</ol>
.

List markers inside block quotes and code fences
.
> i. one
> ii. two

```
a. code
```
.
<blockquote>
<ol type="i">
<li>one</li>
<li>two</li>
</ol>
</blockquote>
<pre><code>a. code
</code></pre>
.

An invalid Roman numeral stays in a paragraph
.
VV. foo
VVI. bar
VVII. baz
.
<p>VV. foo
VVI. bar
VVII. baz</p>
.

Only a first number interrupts a top-level paragraph
.
I need to buy
b. new shoes
c. a coat
d. a plane ticket

I also need to buy
ii. new shoes
iii. a coat
iv. a plane ticket
.
<p>I need to buy
b. new shoes
c. a coat
d. a plane ticket</p>
<p>I also need to buy
ii. new shoes
iii. a coat
iv. a plane ticket</p>
.
