"""A report page's body, read as tables with named columns.

The reader says what it could not read rather than guess. It reads a page so:

1. The body is the stretch between the header's separator line and the footer's
   separator line: the rule wider than half the page nearest to where the
   page layout (PageLayout) puts each line, or, without a layout, where a
   report usually puts them (35 mm from the top, 20 mm from the bottom). Only words wholly inside it are
   read, but for a note's: a word lying within a shape filled in a light
   colour along a path that is not a rectangle (Page.shapes: a sticky note
   with a folded corner drawn over the table) is not read. A page
   on which either line cannot be placed gives no table.
2. The lines. The words sharing a baseline, grouped as the PDF reader groups
   them (document.baseline_rows), are taken top to bottom: each group joins the
   nearest line begun above it, the last one begun, when the baselines of a
   word of each lie within LINE_SHIFT (0.27) of the type size (the larger of
   the two) and none of its words overlaps one of the line's horizontally;
   otherwise it begins a line. So the cells of a row set on slightly different
   baselines (a mark in smaller type, a cell set half a millimetre lower, a
   bold cell in larger type) are one line, while two lines of a header set in
   different cells lie further apart, and two lines of one cell overlap, so
   each stays a line of its own. Joins can chain: a group near a word that an
   earlier group brought to the line joins it too, so one line can hold
   baselines further apart than LINE_SHIFT. The groups' order matters too: a
   line begun between a group and a line it would otherwise join keeps it from
   that line.
   The header. A table starts at a header row: a line of the body whose words
   are all bold, that has at least two segments (words set together on the
   line), and is neither a standalone block of paired fields nor a title
   band (rule 4). A body with no such line gives no table. The header takes
   in the all-bold lines set close to that row:
   upwards, each one whose baseline lies less than one type size (the size of
   the line under it) above the line under it, and which no earlier table on
   the page took; downwards, each one whose baseline lies within one line pitch
   (LINE_PITCH, 1.5 times the type size of the line above it) under the line
   above it. A header may so be set on any
   number of closely set baselines: cells on two or three lines, one-line cells
   centred between them, a label set just above. Other lines above the header
   (a sub-title, a phase line, a bold heading a full line up) are not part of
   the table.
   A header row set over a band that the lines taken in under it are drawn in
   is no line of their header: when those lines, from one of them down, are
   drawn in a band (rule 3) whose top border runs unbroken across it (its
   pieces joined where they meet, an end within SNAP of the next piece's), and
   the header row and the lines taken in above it lie over that border (each
   word's foot no more than SNAP under it, within the band's outer sides) with
   no border drawn above them, the header ends at that line: a table's title
   set in bold just above the band its header is drawn in, in several
   segments, is a header of its own, which over the header row under it reads
   as a title (rule 4), and the band's lines are the next table's header. A band whose top border runs in
   pieces with a gap between them is not so read: tables set side by side are read apart first (rule 8), and
   on each side the band's top border runs across it.
   A header drawn in a band of cells (rule 3) then ends at the band's bottom
   border: when its lines down to the header row, or down to a line taken in
   under it, are drawn in a band of their own, and every word of each line
   taken in after them lies under that band's bottom border (a piece of it
   drawn over the word, the word's top no more than SNAP above it) and within
   its outer sides, those lines are left out of the header and read under it by
   rule 4 (a group's first heading set close under the header, a line of a
   blank form). The first such band, from the header row down, is taken.
   Last, a header drawn in a band takes in the header row set directly under
   it, itself in a band whose top border is the first band's bottom, when, read
   as one header, a line of the upper one holds a label (rule 3). The lower
   row may have plain words when its band divides the upper band's cells
   further while keeping their edges, and each subdivided cell has bold words
   in all but one subdivision. A row of labels set more than a line pitch
   above the header (a group name over its id,
   name and code) is the header's top level, not a table of its own. The lower
   header ends at its own band's bottom, as above, before the two are read as
   one.
3. The columns. A header drawn in two or more cells is read from them: a report
   generator may draw a piece of border per cell, along the top of the header's
   band and along its bottom (Page.edges). The band lies between the nearest
   border drawn above the header's words and the nearest drawn under them, each
   over them and within BAND_REACH (8 mm) of them; a border drawn in white does
   not show and is not looked at, nor is a vertical one but where said below
   (a side drawn upright across a line). Its cells lie between
   the places where the borders' horizontal pieces end, ends within SNAP
   (0.6 mm) of each other being one. Along the band's top and bottom, which the
   row above and the first row may share and cut where their own cells meet, an
   end is a side of a cell only where pieces of both end. A piece drawn between
   them, within their outer ends, ends at sides (a label's cell drawn over its
   columns' cells, which are then the band's cells; a box drawn beside the
   table lies outside the band). And where the bottom is cut between two
   segments of the header's lowest line with no side between them, the cut is a
   side (the headings set under a label whose cell has no border beneath it; of
   several such cuts, the one nearest the midpoint of the gap between those
   segments). Where it is cut between two words of that line with no side
   between them, and a side is drawn upright at the cut across the line (a
   vertical piece of border that shows, within SNAP of the cut, across the
   line's middle), the cut is a side too: headings set closer than a word
   space under a label, one segment, each in a cell of its own. A box is a
   stretch over which the band's top and its bottom each run unbroken (their
   pieces joined where they meet): no end along them cuts it. Where every word
   of the header lies in boxes, a side drawn upright inside one, from its top
   or from a piece inside it down to its bottom, across the header's lowest
   line, is a side (headings drawn in one box with their sides drawn between
   them). A band of fewer than two cells is no band (a box with nothing drawn
   inside it is read from its words, below).
   Each word of the header names the cell its centre lies in (the left one at a
   side two cells share; beyond the band's outer sides, the nearest cell),
   unless it is a label: a word whose own cell lies over no fewer than two of the
   band's cells in which words of lower lines of the header lie. Its own cell's
   top is the narrowest of the pieces of border drawn above the word, from the
   band's top down, that span its centre and lie within SNAP of the lowest of
   them (a title's box drawn along the band's top is wider than the cell's own
   top); a cell of the band lies under it when it lies within its ends, give or
   take SNAP, and within its sides where drawn: the nearest side drawn
   upright across the word's middle left of the word and right of it, clear
   of it (a middle band of labels whose top is drawn whole over them all,
   each label's cell drawn apart by its sides alone); and a piece over every
   cell of the band (the band's top drawn whole) is no label's cell, unless a
   piece is drawn under the word inside the band (its underline): its cell
   then lies within that piece's ends too. In a band drawn as one box, one
   piece along its top and one along its bottom from its left side to its
   right (no cell drawn by pieces of its own), the cells the columns are
   named from are first cut between its headings (the band keeps its drawn
   cells for the rules below): a heading is a segment of a header line set
   down to its lowest line (its foot below that line's top) with no word of
   a lower line under it, and two headings side by side, the one wholly left
   of the other, with nothing drawn between them (no side of the band, no
   end of a piece of border along it or inside it, no side drawn upright),
   are cut at midway across the gap between them: headings in a box drawn
   without sides between them, under a label's underline or beside it. A
   label names each cell under it in which words of lower lines lie, its
   words before theirs (a heading over its numbered cells, a group over
   its counts). A column is a cell named by its
   words, top to bottom; a cell that no word names, under a label or not, joins
   the column on its left, and the cells before the first one named join it.
   A header drawn in no such band (no border above it or none under it, or one
   cell) is read from its words. Its lines are first cut between headings set
   close: a word that is two words set flush, a lower-case
   letter then an upper-case one set apart (Word.parts, CASE_GAP_EM in
   document.py), is read as those words, and a segment is cut between two words
   with no space character printed between them set HEADING_GAP_EM of their type
   apart or further (a word space, printed or moved, is narrower). The columns
   start as the segments of the header's first line, left to right. Each later
   line of the header, top
   first, joins each of its words to the column it overlaps horizontally most.
   A column takes the words of one segment of a line only, the segment
   overlapping it most, unless two segments of the line or more have words
   overlapping it, or lie within the ends of a piece of border drawn under it
   and over them (its underline), and it is set in type no larger than theirs
   (a table's title set over its headings is larger): it is then a label over
   them, each
   of them a column of its own named by the label's words, then its own, and
   the label no column of its own (a group over its counts, a
   label over its distances). Words that overlap no column, or whose column
   another segment of the line took, are a column of their own, one per run of
   such words in a segment. A column widens to cover its words, and its name is
   its words, top to bottom.
   In a header whose headings are centred on its height (a heading of one line
   set on a line between its first and its lowest), a heading set on the
   lowest line with no word of the header over it is the lowest portion of a
   heading whose upper part is a label: it takes the label of the column
   beside it that a label names (not by its underline, whose ends say which
   headings it names), or of a label's own column beside it (one set wholly
   above the line of those headings of one line, with nothing under it), in
   type no larger than its own; of two, the label whose middle lies nearer its
   own. A label's own column that so names a heading is no column of its
   own. Repeated, a label so names a run of such headings beside it.
4. The rows. The lines under the header are taken in turn, down to the end of
   the body or to the line that ends the table, and each is judged in this
   order:
   - in a table that rules its records (the grid, below), a line set more
     than a line pitch under the grid's body and under the line above ends the
     table when it lies beyond the grid's sides, holds a segment wider than
     NOTE_WIDTH (0.7) of the grid, or, in a frame, when no line drawn in a
     band as wide as the header's follows before a line starting a table
     outside the grid of the line above it (the grid resumes);
   - a title band ends the table, even inside the grid of the line above;
   - a line in a ruled grid's body (a grid that rules its records) is a row,
     whatever its weight, segments or colon (a bold label of a form's block, a
     note, a remark running across the record, a bold line of two segments
     inside a record), unless it repeats the header's headings;
   - a single segment with a bold label ending in a colon followed by plain
     type ends the table unless the table's frame encloses it: it lies
     between the frame's sides, under the header band, over a border drawn
     across the frame (the grid, below; of a header drawn in a band of one
     cell too). It is then a row. Running text wider than NOTE_WIDTH of a
     table drawn as cells ends it too. A wide segment in a side table stays
     in the table when its frame encloses it or its neighbour shares the
     line (rule 8);
   - two or more labelled fields make a row where the frame encloses them.
     Elsewhere they are skipped. Each label ends in a colon and its value can
     share its segment or occupy the next one;
   - a band that spans occupied subdivisions in every heading cell supplies
     panel titles and is skipped with the panel contents;
   - a group's heading (below) is a row;
   - a bold line that fits a drawn table can be a body row when it shares a
     border with the preceding row, and lies in the frame of a grid that
     rules its records or is drawn in a band whose sides are all sides of
     that row's band, or the other way round (it divides or joins its cells;
     or either is drawn in none); or when it aligns with nearby data.
     Repeated headings in a drawn band can begin another table;
   - a bold line of two segments or more under the table's rows is a row, not
     a new table's header, when it is set directly under the line above
     it (its top within half a line pitch of that line's foot), no all-bold
     line is set under it closer than it is set under the line above (a
     header's next line), each of its words fits a column (rule 5) and no two
     of its segments share one, it fills fewer columns than the table has,
     and a cell of it ends within SNAP of where the cell in its column of the
     line above ends: a day's total under the day's rows, its figure set flush
     with theirs;
   - a bold line of a single segment ends the table (a "Legend:" or notes
     heading, a title over the next table), unless rule 2 took it in under a
     header drawn in a band and the band's bottom left it out of the header (a
     line of a blank form set close under its header), or it goes on with the
     rows. It goes on with the rows when the line above it is not all bold, it
     is set directly under that line (its top within half a line pitch,
     LINE_PITCH of its type size, of the line's foot) with no border drawn
     between them over it, its first word starts within SNAP of where a
     segment of a line of the table's body above it starts (not the header's),
     or, in type no larger than the line above's, it ends where the cells
     over it end (of the segments of the body's lines that lie over it, one
     at least and half at least end within SNAP of where it ends), and
     the line under it starts no table: a wrapped cell's second line in bold
     (a function's last words under its first), a form's bold label under the
     value above it in its block, an ellipsis under the rows, a value set
     flush right in its column on a line of its own under a record (a time
     behind under the finish time, a status under a line that prints none).
     It is then a row of its own (rule 7);
   - any other line is a row, its words placed by rule 5.
   The grid. Under a header drawn in a band (rule 3) the drawing is read as
   one grid. Its outer sides are the band's. Its rules are the pieces of
   horizontal border under the band, longer than SNAP and within its sides,
   but for marks and strokes. A mark is a closed box drawn around one
   value: a top and a bottom with the same ends joined by sides, holding a
   word, no taller than a line (LINE_PITCH times the body's largest type
   size), narrower by more than SNAP than the band's cell holding its
   middle, neither its top nor its bottom meeting another piece at its
   level. A stroke is a piece drawn from a word's start within its
   height: it strikes the word out or underlines it. Its frame ends where
   its outer sides, drawn down from the band's bottom, end. Its body starts
   at the band's bottom and ends over the header (rule 2) of the first line
   under it that starts a table: in a frame, one not drawn in a band of the
   header band's cells; and one with a piece drawn between its header and
   the line above (a header row set inside a record starts nothing).
   Framed, the body ends at the last rule drawn across the frame (its pieces
   joined) over the frame's end. With no sides, it ends at the last rule
   drawn across it, each within BAND_REACH under a line set since the one
   before, all drawn alike from the first (in pieces, one ending at a side
   between its outer sides, or whole), a rule drawn whole with no side drawn
   down from its ends (the upper edge of a box drawn under the table is another
   drawing); and before a rule with a piece that does not end where a piece
   of the band's top or bottom border ends (another drawing).
   A rule parts a line from the record read above it, compared with
   the record's last line that the rule does not cross (a cell set across a
   border that does not run over it, a label centred beside its two lines,
   lies on neither side), when it runs over a value of either line and lies
   under the midpoint of a line it runs over a value of and under the whole of
   one it does not, give or take SNAP. A value of a line is a word (its
   centre), or a cell filled to show one (a value drawn, not printed: a
   fill within one of the band's cells, its height holding the line's
   middle, no taller than LINE_PITCH times the line's type size).
   A table rules its records when its rules part the lines in its frame (its
   body and any table under it, lines beyond its sides left out) into two
   records or more, and the drawing shows they are records: a piece drawn
   across only some of the grid's cells (at a level not drawn across the
   frame) parts two lines, not as an upper or lower border of a band either lies
   wholly in (a cell drawn around a line), so that the records are ruled off
   beside cells they share (a group beside its members); or, the rules
   all drawn across the grid, the records of several lines hold fewer than
   RECORD_LINES (5) lines on average. More, and its rules part sections,
   each line a record. In a table that rules its records, the lines of one
   record in its frame are one row, their cells joined in reading order and
   their boxes combined; a table that does not is read by the text rules,
   each line a row (rule 7).
   A line is a group's heading (a label's line over its members, a section
   over its rows) when it is not the body's last line and does not finish with a
   colon, unless it heads a block of rows (below); it is a line of a single segment, or, under a table drawn as cells, a
   line whose words all lie in column one (rule 5: a country's code and
   its name set apart); it starts in column one, not right of where that
   column ends nor left of where it starts by more than two letters of one word
   may lie apart, WORD_GAP_EM of its type size (the side bearing of its first
   letter), the first column of a table read from its words being its header's
   extent; in plain type, it runs on past the end of the first column (set
   across the table, not in its cell): past its cell's side, or, in a table
   read from its words, past where the second column's header starts (the first
   column's header may be one short word over long names, and a wrapped name's
   rest is no heading); and the line under it is a row of the table (two
   segments or more, no header row, each of its words fitting a column, rule 5)
   or a group's heading in plain type (a phase's line over a second heading).
   Under a table drawn as cells, a line across which a side of its cells is
   drawn between two of its words (a vertical piece of border that shows,
   across the line's middle, within SNAP of where two columns meet, clear of
   the words on either side) is no group's heading: its words lie in cells of
   their own, and it is a row (a number and a name, the line's other cells
   empty, inside a table's run of records).
   An unruled bold segment can also start a group in a later column. It
   starts inside that column and sits clear of the next row. Two following
   rows establish the pitch. Require heading_gap <= row_pitch <=
   min(2 * heading_gap, 2 * LINE_PITCH * row_size), with SNAP on both bounds.
   Use the larger type size across those rows for row_size.
   A line ending in a colon heads a block of rows ("Contacts:" over the
   contacts set in a list's columns) when it is bold, set apart from the
   line above (not directly under it, as above), with no border drawn between
   it and the line above over it nor between it and the line under it over
   either, and the line under it shares a left or right edge (SNAP) with a line
   of the table's body above it in three cells or more, half its cells or more
   (its cells are the table's cells); it must then meet the other conditions.
   Its words go whole to column one, and its index is in
   `BodyTable.groups`, so that a caller can leave it out.
   A title band is a bold line drawn in one cell as wide as the header band
   drawn directly under it (a block's title and its rank over a grid's
   header, in one frame with other such blocks): the line under it is a header
   row drawn in a band (rule 3) whose top border is the border drawn under the
   bold line; the borders drawn above and under the bold line (rule 3) each run
   unbroken across that band, from its left outer side to its right; no side is
   drawn from one to the other between those sides (a side drawn in white does
   not show and is not looked at); and the band under it draws a side between
   two segments of its header row. It starts no table and names no column,
   though its borders' pieces meet where a row of labels' cells would (rule
   2's last case), and it ends the table above it.
   A header read from its words that is set in one closed box, and under which
   no row is read and no line left out, gives no table: a line of names framed
   alone (the stage names over a tree diagram). The box is a border drawn above the
   header and one under it (rule 3), and a side drawn from one to the other at
   their left ends, left of its words, and one at their right ends, right of
   them, each side within SNAP of both borders' ends; a side drawn in white
   does not show and is not looked at, and lines drawn further out (a page's
   frame) close no box.
   Nor does a header under which no row is read and no line left out that
   reads as a title or a label (`_titled`): one a word of which ends in a
   colon (a box of "label: value" pairs set in bold, drawn as cells or not),
   or one read from its words that has TITLE_COLUMNS (three) columns or fewer
   (a line of a place and a day over the body, a panel's title, a frame of
   label lines set in bold) or over a header row (a title line of more
   segments over a table's header, a row of labels set apart above it). A
   header drawn as cells with no word ending in a colon, or one read from its
   words with more columns over a line that ends it (a bold title, a notes
   heading), is still a table with no rows.
5. In a table drawn as cells, a line of a single segment goes whole to the
   column whose extent holds its first word's centre (a sub-heading, a name
   running over its cell's side), unless one of the cells' sides is drawn across
   it between two of its words (rule 4); each word of such a line, and of a line
   of several segments, goes to the column that holds its centre, the left one
   at a side two columns share; a word outside the band fits no column. In a
   table read from its words, a word belongs to the column whose header it overlaps horizontally
   most. A segment holding a word that overlaps none lies outside the table
   when it starts more than a column gap (the narrowest space between two
   neighbouring segments of a single line of the header, over its lines of two or
   more segments) left of the first column or right of the last column's end,
   and, where the header is drawn between a border above it and one under it
   across the table (a band of one cell, rule 3), outside that band's outer
   sides (the table reaches them: a total's label set at the frame's left):
   its words that overlap no header fit no column. Otherwise such a word stays
   with the words it is set with: a segment none of whose words overlaps a
   header goes whole to the nearest column, by the distance between their
   centres (the column's and the segment's), and a word that overlaps none goes
   to the column of the nearest word of its segment that overlaps one (the last
   words of a name wider than its heading stay in the name's cell). Between two
   at an equal distance, the left one is taken. So a short mark set just right
   of the last column under no heading of its own (a qualifier, a record) joins
   the last column's cell. A line holding a word that fits no column is left
   out of the rows and counted in `unplaced`. The words of one row in one
   column are joined with a space, left to right.
6. A column with no word in a row is an empty cell, so a row without a rank
   keeps its other cells in their columns.
7. Wrapped lines are not merged into the row above, but in a table that rules
   its records (rule 4): a continuation line is a row of its own, for a
   caller that reads the table to judge.
8. Tables set side by side. A header (rules 2, 3) heads tables set side by
   side when it is drawn in a band with a gap: an interval between two of the
   band's sides, wider than SNAP, over which neither its top border nor its
   bottom border is drawn, and in which nothing else drawn shows between them
   (a border, a side, a picture or a dark fill); and when the band names two
   columns or more either side of every gap (two of its cells there hold words
   of the header: a block of row labels
   under one heading, drawn apart from the columns beside it, is no table of
   its own). The header is the whole header rule 2 reads, a row of labels over
   it included, and the band looked at is that of its lines from one of them
   down, the first with such gaps: titles set in a line over the tables, or a
   title band of one cell over each, do not hide it. A header that crosses a
   gap (a segment of it runs over the whole gap) heads no tables set beside one another.
   The page is then cut at the middle of each gap, from the header's first line
   on, until a line crosses a gap (a segment of it runs over a whole gap, or it
   lies under a border drawn across one, its pieces joined, lower than the
   band's top) or starts what follows the tables: a header row that heads
   other tables set side by side, or one with words on two sides or more,
   unless the line under it is a header row that heads other tables set side
   by side (a title over each of them). Each side is read as a body of its
   own, by rules 2 to 8: of the page it keeps the words and the drawing whose
   centre lies on it, and the segments cut there; its lines are its words of
   the lines cut, grouped again (rule 2). If a side contains rows, its header
   must start a table. Its drawn cells may separate headings set too close to
   make distinct text segments. If a side still has no readable header, the
   reader keeps the page together. A header drawn as cells on a side
   reaches the gap's middle beside it, its first column leftwards and its last
   rightwards, so that a mark set in the gap is read in the nearer table's
   outer column. The tables are given in reading order, band by band and left
   to right: of the next table of each side, the one whose header starts
   highest, unless the next table of a side further left starts on that
   header's first line (its top above that line's foot).

Known limits: some layouts are misread, and a caller reading the tables must
allow for them. First, those of any table:

- Outside a drawn band, a line starts a header by its weight and segments. A
  header set in plain type gives no table, and a bold stamp set on the title's
  baseline makes that line a header row of two segments: a junk table comes
  before the real one when a line under it is read as its row (with none, it
  reads as a title, rule 4). A join of rule 2 can change what kind of line a
  line is: a plain mark set just off a bold header row joins it, so the row is
  no longer all bold and its table is lost; and two bold lines of one segment
  in two sizes, set close together (a name over a result in smaller type),
  become one bold line of two segments, which is taken for a header row.
- A group's heading in bold that rule 4 does not take for one ends the table as
  other bold lines of one segment do: one set left of where the first column
  starts by more than WORD_GAP_EM of its type size (in a table read from its
  words, where the first column's header starts), one ending in a colon whose
  block is not set in the table's cells or is drawn in a box of its own, and
  one over a line that is neither a row of the table nor a heading in plain
  type (a second heading in bold, a value or a box of one line ending within
  the first column, a line with a word that fits no column). Under a table
  drawn as cells, a heading of one segment wider than NOTE_WIDTH of the table,
  in either type, is running text and ends it too. The lines that follow, up to
  the next header row, are dropped without being counted in `unplaced`.
- A line of a single segment with no colon at the table's left edge over a row
  of the table is taken for a group's heading, and it and the lines under it
  read as rows: in bold (a "Legend" over a mark and its meaning), or in plain
  type running on past the first column (a remark set in the table). So is a
  bold "Legend:" set a line apart under the rows with no box of its own drawn
  around it, when the marks under it start where three of the table's cells
  start. And a bold line of one segment set directly under the last row where
  a cell starts (a title set tight under the rows over a line that is no
  header, a legend's heading in no box) goes on with the table as a row.
- A group's heading set in a later column over a single row (a phase's name
  centred over its one row), and one set in a band of its own
  under the box of the rows above (a piste's heading under the last bout's
  box), end the table: the reader cannot tell them from a small table's title
  or a legend's heading, which sit so.
- Tables set side by side are read apart only where the band their header is
  drawn in has a gap (rule 8). Tables abreast under one header read from its
  words, in one frame whose borders run across them (panels divided by drawn
  sides), with a picture between them (a chart beside each small table), or
  with their headers drawn in bands at different heights, are read as one
  table, a line of each one row; so, by design, is a block of row labels under
  one heading drawn apart from the columns beside it.
- On the sides of tables set side by side (rule 8), the page is cut at each
  gap's middle: a word of one table set past it is read in the other, where it
  may fit no column. The sides end at the first line that crosses a gap or
  starts what follows the tables: a word of a row run over a whole gap ends
  them, the rows under it then dropped; and so do two header rows of the
  tables, set on one printed line, that start no tables of their own (bold
  totals on one baseline), what follows them then read across the page. A
  second header line without enough bold words in its subdivided cells may
  still be read as a data row.
- A row with a cell printed on two lines, one half a line above the row's other
  cells and one half a line under them (a date, then a time, each 0.58 of the
  type size from the row), is read as three lines, not as the one row it is.
- A row's second line is a row of its own (rule 7), its words in the columns
  they lie in, whether it is a wrapped cell's continuation (a long name's
  second line) or a line with cells of its own (a line of times, a
  line of details): a caller that wants a wrapped cell whole joins it
  to the row above. In a table that rules its records the drawn borders tell
  the two apart (rule 4); elsewhere it needs each row's own drawn cells, which
  a report may draw in white. Neither the type, nor where the cell above ends,
  nor the line's place under its cells tells them apart: a second name
  under a pairing's heading lies as a heading's second line does.
- Two words of one cell split where the type changes, with no space between
  them (a bold figure, then a mark in plain type set against it), are joined
  with a space: the reader cannot tell them from two words set a narrow space
  apart, as a long name squeezed into its cell is. The PDF reader keeps whether
  a space character separates two words (Word.spaced), which the reader reads
  in a header only (rule 3).
- A value whose column has no heading of its own (a mark, a qualifier, a
  penalty) is no column of its own. Drawn as cells, it is read in the column
  its cell joins (rule 3), beside that column's own words; read from its words,
  in the column of the nearest word of its segment, or, set apart from the
  row's other cells, in the nearest column, which may be the one on its right
  (rule 5).
- A value shown by a filled box or another drawing, not by a word, is not read:
  its cell is empty (rule 6).
- A line of units set under a heading is that heading's last line: the column's
  name ends with it (rule 3). A mapping names the heading as read, or gives an
  alias.
- A tree diagram (boxes joined by lines) is not read: its framed line of stage
  names gives no table (rule 4), and so, whatever it heads, does any header framed
  alone in one box with no row under it. The page of such a diagram gives only its
  other tables (a summary); reading the diagram itself is the work of another reader.
- Whether a header with no row read under it is a table's or a title's is told
  by its colons, its columns and the line under it alone (rule 4): whatever it
  heads, a header with a word ending in a colon, or read from its words with
  three columns or fewer or over another header row, gives no table when the
  reader reads no row under it (rows all ending the table at once, or none
  printed), and its words name no column.

Drawn as cells. The drawn cells are read only where a header is drawn in a band
of two or more cells (rule 3): a header with no border drawn within BAND_REACH
above it or under it, or in a band of one cell, is read from its words, with
the limits further down. The rows' borders are read as one grid (rule 4).

- Where every rule runs across the whole grid, the drawing does not tell a
  table that rules its records from one that rules groups of them (by category,
  by batch, by person), and whether it rules its records is counted (rule
  4): parts of fewer than RECORD_LINES lines on average are records, each one
  row, and parts of more are sections, each line a row. So a frame ruled into
  sections of a few full lines joins each into one row, and records of five
  lines or more ruled across the grid (a form's reviewers, a group's card)
  are read line by line. Only a rule drawn across some of the cells, beside
  cells the records share, shows records whatever their length.
- A rule parts two lines only where it runs over a value of either: a
  rule drawn in columns where neither line has a word or a filled cell parts
  nothing, though it parts records of several lines in those columns (two
  matches ruled off beside one cell listing both matches' officials are one
  record). A value drawn by another drawing than a fill within one cell (a
  tick, a symbol drawn as a path) is no value.
- A note is told by its shape only: one drawn as a filled rectangle, or in a
  dark colour, is read as the table's text, and its lines may join a record.
- The frame ends where its sides end, the body at the last border drawn across
  it: a note drawn under that border, inside the sides, ends the table. A bold
  line of two segments in a band of other cells, sharing the last row's border,
  is a row while the frame's sides run on beside it, and heads a table of its
  own under a frame closed at that border.

- A border drawn in a spot colour at full tint, or in a palette's colour, may
  be taken for white and not looked at (document.py, `_white`, which reads such
  a colour as a grey level): a table drawn in it is then read from its words.
- A bold data row without a supporting grid boundary or sufficient alignment
  with adjacent rows can still begin another table. A repeated heading in a
  shared grid needs evidence from the drawn cells and their labels.
- A title band is told by the sides drawn: over a header band that draws no
  side between its cells, or drawn with a side between its own segments, a bold
  line in a band touching the header's is a row of labels when a cell of it
  lies over no fewer than two of the header's (rule 2), its words naming them, and
  otherwise a header of its own; the reader cannot tell a block's title from a
  header's top level of labels by the borders alone. A title band in plain
  type is a row.
- A bold line of one segment that is no group's heading, outside the main part of a
  grid that rules its records, is a row only when set close under the header
  (rule 2): further down a blank form's grid, under empty rows, it ends the
  table as other bold lines of one segment do, and the
  lines after it up to the next header row are dropped without being counted in
  `unplaced`.
- A label is read only where its cell's top is drawn over its columns' cells
  and no others: one whose cell's top is drawn over part of them names the
  cells that part lies over; and one under the band's top drawn as one piece
  over every cell, with no top of its own, is no label, its words naming the
  cells their centres lie in. A row of labels set more than a line pitch above
  the header, in a band that does not touch the header's band, is a header of
  its own, a table with no rows (rule 2), or none when a word of it ends in a
  colon (rule 4).
- Two neighbouring cells set within a word space of each other with nothing
  else on their line (a time, then a name) are a line of one segment, which
  goes whole to the column of its first word (rule 5): the second cell is read
  in the first.

Read from its words. A column is known by its header's words alone: the reader
does not take a column's extent from its cells down the rows (a left-aligned
column running from its cells' common left edge to the next column's). A report
that draws no cells is so read with these limits too:

- A cell and the next column's set within a word space of each other (a long
  name, then its code) are one segment: a word between them goes with the
  nearer of the two, wherever the name ends. A cell set right-aligned under a
  narrow first heading, starting more than a column gap left of it (a date),
  fits no column, and its line is left out.
- A label set over a group of columns (a heading over its sub-columns, a
  group over its counts) names those it overlaps and, in a header centred on
  its height, those set beside them on its lowest line with nothing over them
  (rule 3). In a header set on its lowest line, a heading under the label
  that it does not overlap keeps its own name; one that it overlaps alone is
  read as its heading's first line. A table's title set over two headings or
  more in their own type is read as their label, and so is a heading's second
  line of two segments under its first. A row of such labels set more than a
  line pitch above the rest of the header is a header row of its own, over
  another: it gives no table (rule 4), and its words name no column.
- A group's first heading set in bold within a line pitch under the header row
  joins the header as one more of its lines (rule 2): its words join the names
  of the columns they lie under, or name columns of their own, and the group
  has no heading row.
- A bold data row (a total or a group line, or a group's heading in two
  segments) is a header row, unless rule 4 reads it as a row: set apart
  from the rows above it, filling every column, with no cell ending where the
  line above's cell in its column ends (a total whose figure is not set flush
  with the figures above it, a label alone), or with a bold line set close
  under it, it starts a new table, or none when no row is read under it and it
  has three columns or fewer or another header row follows (rule 4), or,
  directly under the column header, joins it as a further header line. A day's
  band set a line apart over its rows, a group's line of two segments over its
  members set apart, are so read.
- A bold value set on a line of its own under a record goes on with the table
  only where it starts where a cell of the table's body starts or ends where
  half the cells over it end (rule 4): one set otherwise, or in larger type
  than the line above it, ends the table, and the lines after it up to the next
  header row are dropped without being counted in `unplaced`.

The reader gives tables, and judges none of them.

The switch: read_body_tables reads with the layers LAYERS names, or those it
is given (reading.Layer). With none on, as above; with any on, each page through the engines' contract
(reading.py): the reader is then an engine (reader_engine) whose tables are read back from what it
gives (reading.as_body_table), the same with the seam alone. LAYERS names the layers on.
"""
from __future__ import annotations
import bisect
import math
from collections.abc import Iterable
from dataclasses import dataclass, field, fields, replace

from . import columns, lattice, records, witness
from .document import PT_PER_MM, WORD_GAP_EM, Box, Edge, Page, PdfDocument, Segment, Word, baseline_rows
from .bands import PageLayout, find_separator
# BodyTable lives with the engines' contract (reading.py) and is given from here as before.
from .reading import (BodyTable, Engine, Evidence, HeaderCell, Layer, Mark, RowRead, Source, TableReading,
                      as_body_table, table as reading_table)

# Where a report usually puts the separator lines, for a page with no
# layout given: mm down from the top margin, and mm up from the bottom.
HEADER_LINE_TOP = 35.0
FOOTER_LINE_BOTTOM = 20.0
# A line of the column header lies within this many type sizes (of the line
# above it) under the line above it.
LINE_PITCH = 1.5
# Words whose baselines lie within this share of the type size (the larger
# of the two) are on one line of a table when they do not overlap
# horizontally. Inside one printed row of the reports it was measured on the baselines
# differ by up to 0.17 of the type size (a mark in 8 pt type beside 10 pt,
# a cell set half a millimetre lower, a bold cell in larger type); two lines
# of one header, set in different cells, differ by 0.41 or more (1.3 mm in
# 9 pt type). 0.27 lies between, about 1.5 times from each, as WORD_GAP_EM
# lies between its two measures in document.py.
LINE_SHIFT = 0.27
# How far from a header's words, in mm, the borders of the band it is drawn in may lie (rule 3): the nearest
# border drawn above its words and the nearest drawn under them, each within this reach. A header of one line
# may sit 4 mm under its top border, centred in a cell drawn as high as a header of several lines.
BAND_REACH = 8.0
# Two horizontal pieces of a border, or two of their ends, this close, in mm, are one: a producer may draw a
# border twice, a line and a thin rectangle a tenth or two of a millimetre apart.
SNAP = 0.6

# A table whose rules all run across its grid rules its records (rule 4) when the parts its borders cut that run on
# several lines hold fewer than this many lines on average: more, and they part sections of records. The drawing
# does not tell a table ruled by record from one ruled by group, which a reader of the page does (it applies where a table
# draws a border between its records): five keeps apart the entries of groups of 9 to 13 lines, and those of groups
# of 4 to 8 lines that a reader of the page reads apart, though records of five to twelve lines ruled across the grid are then
# read line by line. A rule drawn across only some of the cells shows records whatever their length.
RECORD_LINES = 5
# A line of one segment wider than this share of a table drawn as cells is running text under it: it ends the
# table (rule 4).
NOTE_WIDTH = 0.7
# A header read from its words, with no row read under it, that has at most this many columns reads as a title or a
# label (rule 4): a bold line of two segments, or three (a place and a day, a panel's title, a frame of label
# lines). A table's header whose rows all end it at once has more: five headings, on the pages this was measured on.
TITLE_COLUMNS = 3
# Two words of a header line with no space character printed between them, set this many ems of their type apart or
# further, are two headings set closer than the segments of a line are (rule 3): a word space measures 0.2 to 0.4
# em in the headers of every document measured (Arial's is 0.28 em, and a report generator moves the next word
# right by one instead of printing it); the narrowest gap between two headings set close, 0.55 em.
HEADING_GAP_EM = 0.48
# Two type sizes, in points, this close are one: a label set over headings is set in their type, a table's title
# set over them in a larger one (9.1 pt over 7.9 pt, the smallest step measured).
SIZE_SLACK = 0.1
# The layers read_body_tables reads with when it is given none (reading.Layer). A test passes `layers`, or sets this.
# The witness only marks a table, and changes none.
LAYERS = Layer.LATTICE | Layer.COLUMNS | Layer.RECORDS | Layer.WITNESS


@dataclass
class _Line:
    words: list[Word]
    segments: list[Segment]
    beside: bool = False                # on a side of tables set side by side, words of another side share its line

    @property
    def bottom(self) -> float:
        return max(w.box.bottom for w in self.words)

    @property
    def bold(self) -> bool:
        return all(w.bold for w in self.words)

    @property
    def header(self) -> bool:
        return self.bold and len(self.segments) >= 2

    @property
    def paired_fields(self) -> bool:
        """Two or more complete label and value pairs."""
        if len(self.segments) < 2:
            return False
        pairs = 0
        needs_value = False
        for segment in self.segments:
            labels = [i for i, word in enumerate(segment.words) if word.text.endswith(":")]
            if needs_value:
                if labels:
                    return False
                needs_value = False
            elif len(labels) == 1:
                pairs += 1
                needs_value = labels[0] + 1 == len(segment.words)
            else:
                return False
        return pairs >= 2 and not needs_value

    @property
    def note(self) -> bool:
        """A line of one segment whose first words are bold, the last of them
        ending in a colon, and which goes on in plain type."""
        if len(self.segments) != 1:
            return False
        label = 0
        while label < len(self.words) and self.words[label].bold:
            label += 1
        return 0 < label < len(self.words) and self.words[label - 1].text.endswith(":")

    @property
    def size(self) -> float:
        """The line's type size, in mm."""
        return max(w.size for w in self.words) / PT_PER_MM


@dataclass
class _Column:
    parts: list[str]                    # the header's words, top to bottom
    x0: float
    x1: float
    words: list[Word] = field(default_factory=list)     # read from its words: the header's words it is named by
    label: int = 0                      # how many of its words are a label's set over it and others
    drawn: bool = False                 # its label's extent is drawn: the label's underline
    frame: tuple[float, float] | None = None    # read from its words, drawn in a band of one cell: its outer sides
    named_by: list[Word] = field(default_factory=list)  # read from drawn cells: the header's words that name it

    @property
    def name(self) -> str:
        return " ".join(self.parts)

    @property
    def centre(self) -> float:
        return (self.x0 + self.x1) / 2

    def overlap(self, box: Box) -> float:
        return min(self.x1, box.x1) - max(self.x0, box.x0)

    def take(self, word: Word) -> None:
        self.parts.append(word.text)
        self.words.append(word)
        self.x0, self.x1 = min(self.x0, word.box.x0), max(self.x1, word.box.x1)


def _separator_y(page: Page, layout: PageLayout | None, key: str,
                 default: float) -> float | None:
    expected = layout.expected(page, key) if layout is not None else None
    if expected is None:
        expected = default
    rule = find_separator(page, expected)
    return rule.box.top if rule is not None else None


def _shift(a: Word, b: Word) -> float:
    """How far apart two words' baselines lie, in type sizes (the larger of
    the two)."""
    return abs(a.box.bottom - b.box.bottom) / (max(a.size, b.size) / PT_PER_MM)


def _raised_mark(mark: Word, base: Word, tolerance: float) -> bool:
    """Whether a smaller word is raised against the preceding word's right edge."""
    return (0 < mark.size < base.size
            and mark.box.top >= base.box.top - WORD_GAP_EM * base.size / PT_PER_MM
            and base.box.top < mark.box.bottom < base.box.bottom
            and abs(mark.box.x0 - base.box.x1) <= tolerance)


def _joins(group: list[Word], line: list[Word]) -> bool:
    """Whether a baseline group joins a line through a small shift or attached raised marks."""
    if (all(min(a.box.x1, b.box.x1) <= max(a.box.x0, b.box.x0) for a in group for b in line)
            and min(_shift(a, b) for a in group for b in line) <= LINE_SHIFT):
        return True
    for mark in line:
        tolerance = WORD_GAP_EM * mark.size / PT_PER_MM
        if any(min(mark.box.x1, w.box.x1) - max(mark.box.x0, w.box.x0) > tolerance for w in group):
            return False
        if not any(_raised_mark(mark, w, tolerance) for w in group):
            return False
    return True

def _table_lines(words: list[Word]) -> list[list[Word]]:
    """The words grouped into the lines of a table, top to bottom, each left
    to right (rule 2). The words sharing a baseline, grouped as the PDF
    reader groups them (document.baseline_rows), are taken top to bottom:
    each group joins the nearest line begun above it, the last one begun,
    when _joins says so, and otherwise begins a line."""
    lines: list[list[Word]] = []
    for group in baseline_rows(words):
        if lines and _joins(group, lines[-1]):
            lines[-1].extend(group)
            lines[-1].sort(key=lambda w: w.box.x0)
        else:
            lines.append(list(group))
    return lines


def body_words(page: Page, layout: PageLayout | None) -> list[Word] | None:
    """The words of the page's body as the reader places it: those between its header's and its footer's separator
    lines (placed by `layout`, or the usual places), none of them in a note drawn over the page;
    None when either line is not placed (or the footer's lies above the header's)."""
    top = _separator_y(page, layout, "header_line", HEADER_LINE_TOP)
    bottom = _separator_y(page, layout, "footer_line", page.height - FOOTER_LINE_BOTTOM)
    if top is None or bottom is None or bottom <= top:
        return None
    return _between(page, top, bottom)


def _between(page: Page, top: float, bottom: float) -> list[Word]:
    """The page's words wholly between `top` and `bottom`, none of them in a note drawn over the page."""
    notes = [shape.box for shape in page.shapes if not shape.dark]
    return [w for w in page.words if w.box.top >= top and w.box.bottom <= bottom
            and not any(_inside(w.box, note) for note in notes)]


def _stated(page: Page, layout: PageLayout | None, key: str, default: float) -> float:
    """Where the layout states a separator line (the usual place with no layout, or none stated)."""
    expected = layout.expected(page, key) if layout is not None else None
    return default if expected is None else expected


def _placed_words(page: Page, layout: PageLayout | None) -> list[Word] | None:
    """Layer.BODY: on a page where the header's or the footer's separator line is not found, the words between the
    places the layout states for the lines not found and the line found; None when both lines
    are found, or the places lie out of order."""
    top = _separator_y(page, layout, "header_line", HEADER_LINE_TOP)
    bottom = _separator_y(page, layout, "footer_line", page.height - FOOTER_LINE_BOTTOM)
    if top is not None and bottom is not None:
        return None
    top = _stated(page, layout, "header_line", HEADER_LINE_TOP) if top is None else top
    bottom = _stated(page, layout, "footer_line", page.height - FOOTER_LINE_BOTTOM) if bottom is None else bottom
    if bottom <= top:
        return None
    return _between(page, top, bottom)


def _body_lines(page: Page, layout: PageLayout | None) -> list[_Line] | None:
    words = body_words(page, layout)
    return None if words is None else _lines(page, words)


def _inside(box: Box, area: Box) -> bool:
    """Whether `box` lies within `area`, give or take SNAP."""
    return (area.x0 - SNAP <= box.x0 and box.x1 <= area.x1 + SNAP
            and area.top - SNAP <= box.top and box.bottom <= area.bottom + SNAP)


def _line_segments(row: list[Word], segment_of: dict[int, Segment]) -> list[Segment]:
    sources: dict[int, Segment] = {}
    words_by_segment: dict[int, list[Word]] = {}
    attached = False
    for i, word in enumerate(row):
        source = segment_of[id(word)]
        if i:
            base = row[i - 1]
            host = segment_of[id(base)]
            if host is not source and _raised_mark(word, base, WORD_GAP_EM * word.size / PT_PER_MM):
                source = host
                attached = True
        sources[id(source)] = source
        words_by_segment.setdefault(id(source), []).append(word)
    if attached:
        return [Segment(tuple(words)) for words in words_by_segment.values()]
    return list(sources.values())


def _lines(page: Page, words: list[Word], beside: frozenset[int] = frozenset()) -> list[_Line]:
    """`words` grouped into the lines of a table (rule 2), each with the page's segments its words are in; a line
    holding a word whose id is in `beside` is `beside` (rule 8)."""
    segment_of = {id(w): s for s in page.segments for w in s.words}
    lines = []
    for row in _table_lines(words):
        segments = _line_segments(row, segment_of)
        lines.append(_Line(row, segments, any(id(w) in beside for w in row)))
    return lines


def _standalone_fields(page: Page, line: _Line) -> bool:
    """Paired fields without a drawn header band supply no headings."""
    return line.paired_fields and _band(page, [line]) is None


def _header_block(page: Page, lines: list[_Line], start: int, floor: int) -> tuple[int, int]:
    """The column header around the header row lines[start]: the index of
    its first line and of the first line under it. Lines before `floor`
    belong to an earlier table."""
    first = start
    while (first > floor and lines[first - 1].bold and not _standalone_fields(page, lines[first - 1])
           and lines[first].bottom - lines[first - 1].bottom < lines[first].size):
        first -= 1
    end = start + 1
    while (end < len(lines) and lines[end].bold and not _standalone_fields(page, lines[end])
           and lines[end].bottom - lines[end - 1].bottom <= LINE_PITCH * lines[end - 1].size):
        end += 1
    return _reach_up(page, lines, first, end, floor), end


def _band_run(page: Page, y: float, x0: float, x1: float) -> tuple[float, float] | None:
    """The stretch of border drawn at level `y`, its pieces joined (rule 3), that lies over x0..x1, or None."""
    for a, b in _joined((e.box.x0, e.box.x1) for e in _drawn_near(page, y - SNAP, y + SNAP)):
        if a < x1 and b > x0:
            return a, b
    return None


def _reach_up(page: Page, lines: list[_Line], first: int, end: int, floor: int) -> int:
    """Where the header lines[first:end] starts when it is drawn in a band (rule 3): a header is what its band holds
    It reaches up over each bold line directly above it that lies under the border drawn
    above its lines and within that border's run: the top line of a heading set alone on its printed line. `first`
    when no border is drawn above its lines."""
    words = [w for line in lines[first:end] for w in line.words]
    top = _borders(page, words)[0]
    if top is None:
        return first
    run = _band_run(page, top, min(w.box.x0 for w in words), max(w.box.x1 for w in words))
    while (run is not None and first > floor and lines[first - 1].bold
           and min(w.box.top for w in lines[first - 1].words) >= top - SNAP
           and all(run[0] - SNAP <= w.box.x0 and w.box.x1 <= run[1] + SNAP for w in lines[first - 1].words)):
        first -= 1
    return first


def _new_column(words: list[Word], label: _Column | None = None, drawn: bool = False) -> _Column:
    """A column named by `words`; under `label`, a label's column, named by the label's words first, `drawn`
    when the label's underline is."""
    if label is None:
        return _Column([w.text for w in words], words[0].box.x0, words[-1].box.x1, list(words))
    return _Column(label.parts + [w.text for w in words], words[0].box.x0, words[-1].box.x1,
                   label.words + list(words), len(label.words), drawn)


def _join_line(columns: list[_Column], line: _Line, wrapped: bool = False,
               underlined: list[tuple[float, float, float] | None] | None = None) -> list[_Column]:
    """`line`'s words joined to the columns of the header lines above it,
    and the columns of its words that join none. `underlined`: the ends and the
    level of the piece of border drawn under each column, over the line."""
    # Each word's column among those above: the one it overlaps most, or None; a segment lying within the ends of
    # the piece drawn under a column, that column (a label's underline over its headings).
    picks: list[list[int | None]] = []
    for seg in line.segments:
        under = [i for i, ends in enumerate(underlined or ()) if ends is not None and ends[2] <= seg.box.top + SNAP
                 and ends[0] - SNAP <= seg.box.x0 and seg.box.x1 <= ends[1] + SNAP]
        if not wrapped and len(under) == 1:
            picks.append(under * len(seg.words))
            continue
        if wrapped:
            overlaps = [i for i, c in enumerate(columns) if c.overlap(seg.box) > 0]
            if len(overlaps) == 1:
                col = columns[overlaps[0]]
                if seg.box.x0 <= col.x0 + SNAP and seg.box.x1 >= col.x1 - SNAP:
                    picks.append(overlaps * len(seg.words))
                    continue
        picks.append([])
        for w in seg.words:
            best = max(range(len(columns)), key=lambda i: columns[i].overlap(w.box))
            picks[-1].append(best if columns[best].overlap(w.box) > 0 else None)
    # A column takes the words of the one segment overlapping it most.
    overlap: dict[tuple[int, int], float] = {}
    for k, seg in enumerate(line.segments):
        for w, col in zip(seg.words, picks[k]):
            if col is not None:
                overlap[col, k] = overlap.get((col, k), 0.0) + max(0.0, columns[col].overlap(w.box))
    owner: dict[int, int] = {}
    for (col, k), amount in overlap.items():
        if col not in owner or amount > overlap[col, owner[col]]:
            owner[col] = k
    # A column that two segments of the line or more lie under, each with a word overlapping it, is a label set over
    # them, when its type is no larger than theirs (a table's title over its headings is set larger): each of
    # those segments is a column of its own, named by the label's words, then its own.
    under: dict[int, list[int]] = {}
    for col, k in overlap:
        under.setdefault(col, []).append(k)
    labels = set() if wrapped else {col for col, ks in under.items() if len(ks) >= 2
                                    and all(_no_larger(columns[col].words, line.segments[k].words) for k in ks)}
    new: list[_Column] = []
    for k, seg in enumerate(line.segments):
        run: list[Word] = []
        headed: dict[int, list[Word]] = {}
        for w, col in zip(seg.words, picks[k]):
            if col is not None and (col in labels or owner[col] == k):
                if col in labels:
                    headed.setdefault(col, []).append(w)
                else:
                    columns[col].take(w)
                if run:
                    new.append(_new_column(run))
                    run = []
            else:
                run.append(w)
        if run:
            new.append(_new_column(run))
        new += [_new_column(words, columns[col], bool(underlined and underlined[col])) for col, words in headed.items()]
    kept = [c for i, c in enumerate(columns) if i not in labels]
    return sorted(kept + new, key=lambda c: c.x0)


def _no_larger(label: list[Word], headings: Iterable[Word]) -> bool:
    """Whether a label's words are set in type no larger than the headings' under it."""
    return max((w.size for w in label), default=0.0) <= max(w.size for w in headings) + SIZE_SLACK


def _headings(line: _Line) -> _Line:
    """A header line read from its words, its headings set close told apart (rule 3): a word that is two words
    set flush (Word.parts) read as those words, and each segment cut between two words with no space
    character printed between them, set HEADING_GAP_EM of their type apart or further."""
    if not any(w.parts for w in line.words):
        segments = line.segments
    else:
        segments = [Segment(tuple(part for w in seg.words for part in _apart_words(w))) for seg in line.segments]
    cut = []
    for seg in segments:
        run = [seg.words[0]]
        for a, b in zip(seg.words, seg.words[1:]):
            if not b.spaced and b.box.x0 - a.box.x1 >= HEADING_GAP_EM * max(a.size, b.size) / PT_PER_MM:
                cut.append(Segment(tuple(run)))
                run = []
            run.append(b)
        cut.append(Segment(tuple(run)))
    if cut == line.segments:
        return line
    return _Line([w for seg in cut for w in seg.words], cut, line.beside)


def _apart_words(word: Word) -> list[Word]:
    """`word`, or the words set flush in it (Word.parts), each with its own ends."""
    return [replace(word, text=text, box=Box(x0, word.box.top, x1, word.box.bottom), parts=(),
                    spaced=word.spaced and not k)
            for k, (text, x0, x1) in enumerate(word.parts)] or [word]


def _columns(header: list[_Line], wrapped: bool = False, page: Page | None = None) -> list[_Column]:
    header = [_headings(line) for line in header]
    columns = [_Column([s.text], s.box.x0, s.box.x1, list(s.words)) for s in header[0].segments]
    for line in header[1:]:
        columns = _join_line(columns, line, wrapped, [_underline(page, c, line) for c in columns] if page else None)
    return columns if wrapped else _labelled(header, columns)


def _underline(page: Page, column: _Column, line: _Line) -> tuple[float, float, float] | None:
    """The ends and the elevation of the piece of border drawn under `column`'s words and over `line` (no lower than the
    top of its lowest-set word), across the column's middle, the narrowest of the lowest such pieces: a label's
    underline; None when there is none."""
    if not column.words:
        return None
    low, top = max(w.box.bottom for w in column.words), max(w.box.top for w in line.words)
    pieces = [e for e in _drawn_near(page, low - SNAP, top + SNAP) if e.box.x0 <= column.centre <= e.box.x1]
    if not pieces:
        return None
    level = max(_level(e) for e in pieces)
    piece = min((e for e in pieces if abs(_level(e) - level) <= SNAP), key=lambda e: e.box.width).box
    return piece.x0, piece.x1, level


def _labelled(header: list[_Line], columns: list[_Column]) -> list[_Column]:
    """The columns of a header read from its words, with the headings a label is set over beside the ones it overlaps
    (rule 3). In a header whose headings are centred on its height (a heading of one line set on a line between
    its first and its lowest), a heading set on the lowest line with no word of the header over it is the lower part
    of a heading whose upper part is a label: it takes the label of the column beside it, a label's own column (one
    set wholly above the row of the headings of one line, nothing under it) or one a label names but by its drawn
    underline (whose ends say which headings it names), in type no larger than its own; of two, the label whose
    middle lies nearer its own (a label is centred over its headings). A label's own column that names a heading so
    is no column of its own."""
    last = len(header) - 1
    if last < 2:
        return columns
    line_of = {id(w): n for n, line in enumerate(header) for w in line.words}
    on = [{line_of[id(w)] for w in c.words if id(w) in line_of} for c in columns]
    centred = [n for lines in on if len(lines) == 1 for n in lines if 0 < n < last]
    if not centred:
        return columns
    middle = min(centred)

    def lone(j: int) -> bool:                   # a label's own column, with no heading under it
        return not columns[j].label and bool(on[j]) and max(on[j]) < middle

    named: set[int] = set()
    changed = True
    while changed:
        changed = False
        for i, column in enumerate(columns):
            if column.label or on[i] != {last}:
                continue
            beside = []
            for j in (i - 1, i + 1):
                label = columns[j].words[:columns[j].label or None] if 0 <= j < len(columns) else []
                if (label and (columns[j].label or lone(j)) and not columns[j].drawn
                        and _no_larger(label, column.words)):
                    middle_of = (min(w.box.x0 for w in label) + max(w.box.x1 for w in label)) / 2
                    beside.append((abs(middle_of - column.centre), j, label))
            if beside:
                _, j, label = min(beside, key=lambda b: (b[0], b[1]))
                if not columns[j].label:
                    named.add(j)
                column.parts = [w.text for w in label] + column.parts
                column.words = label + column.words
                column.label = len(label)
                changed = True
    return [c for j, c in enumerate(columns) if j not in named]


def _level(edge: Edge) -> float:
    """How far down the page a horizontal piece of a border lies."""
    return (edge.box.top + edge.box.bottom) / 2


def _known(page: Page) -> tuple:
    """What is worked out once a page and kept on it while its edges stay the same: (its edges, their number, the
    horizontal pieces of borders that show in the page's order, the same by level, their levels, its bands)."""
    try:
        cache = page._known
    except AttributeError:
        cache = None
    if cache is None or cache[0] is not page.edges or cache[1] != len(page.edges):
        drawn = [e for e in page.edges if not e.vertical and not e.white]
        by_level = sorted(drawn, key=_level)
        cache = (page.edges, len(page.edges), drawn, by_level, [_level(e) for e in by_level], {})
        page._known = cache
    return cache


def _drawing(page: Page) -> tuple[list[Edge], list[Edge], list[float]]:
    """The horizontal pieces of borders drawn on the page that show (rule 3), in the page's order and by level, and
    their levels."""
    cache = _known(page)
    return cache[2], cache[3], cache[4]


def _drawn(page: Page) -> list[Edge]:
    """The horizontal pieces of borders drawn on the page that show (rule 3)."""
    return _drawing(page)[0]


def _drawn_near(page: Page, y0: float, y1: float) -> list[Edge]:
    """The pieces of _drawn(page) whose level lies between y0 and y1."""
    _, by_level, levels = _drawing(page)
    return by_level[bisect.bisect_left(levels, y0):bisect.bisect_right(levels, y1)]


def _ends(xs) -> list[float]:
    """The positions `xs`, left to right, each within SNAP of the one before taken as that one."""
    ends: list[float] = []
    for x in sorted(xs):
        if not ends or x - ends[-1] > SNAP:
            ends.append(x)
    return ends


def _borders(page: Page, words: list[Word]) -> tuple[float | None, float | None]:
    """How far down the nearest border drawn above `words` lies, and the nearest drawn under them, each over them
    and within BAND_REACH of them (rule 3); None where there is none."""
    top, bottom = min(w.box.top for w in words), max(w.box.bottom for w in words)
    x0, x1 = min(w.box.x0 for w in words), max(w.box.x1 for w in words)
    over = [_level(e) for e in _drawn_near(page, top - BAND_REACH, bottom + BAND_REACH) if e.box.x0 < x1 and e.box.x1 > x0]
    above = [y for y in over if top - BAND_REACH <= y <= top]
    under = [y for y in over if bottom <= y <= bottom + BAND_REACH]
    return (max(above) if above else None), (min(under) if under else None)


@dataclass(frozen=True)
class _Band:
    top: float                          # how far down its top border lies, and its bottom border
    bottom: float
    cells: list[tuple[float, float]]    # left to right


def _band(page: Page, header: list[_Line], *, minimum_cells: int = 2) -> _Band | None:
    """The band of drawn borders the header is set in, and its cells (rule 3); worked out once a page for the same
    lines."""
    key = (minimum_cells, tuple(tuple(id(w) for w in seg.words) for line in header for seg in line.segments))
    known = _known(page)[5]
    if key not in known:
        known[key] = _find_band(page, header, minimum_cells)
    return known[key]


def _find_band(page: Page, header: list[_Line], minimum_cells: int) -> _Band | None:
    y0, y1 = _borders(page, [w for line in header for w in line.words])
    if y0 is None or y1 is None:
        return None
    drawn = _drawn_near(page, y0 - SNAP, y1 + SNAP)

    def ends_at(y: float) -> list[float]:
        return _ends(x for e in drawn if abs(_level(e) - y) <= SNAP for x in (e.box.x0, e.box.x1))

    upper, lower = ends_at(y0), ends_at(y1)
    # Along the band's top and bottom, an end is a side where pieces of both end.
    sides = [x for x in upper if any(abs(x - z) <= SNAP for z in lower)]
    # A piece drawn between them, within their outer ends, ends at sides: a label's cell over its columns' cells.
    left, right = min(upper[0], lower[0]) - SNAP, max(upper[-1], lower[-1]) + SNAP
    sides += [x for e in drawn if y0 + SNAP < _level(e) < y1 - SNAP and left <= e.box.x0 and e.box.x1 <= right
              for x in (e.box.x0, e.box.x1)]
    # The bottom cut between two segments of the header's lowest line, where no side lies between them, is one: the
    # headings under a label whose cell has no border beneath it. Of several cuts there, the nearest the gap's middle.
    segments = header[-1].segments
    for a, b in zip(segments, segments[1:]):
        gap = (a.box.x1, b.box.x0)
        cuts = [x for x in lower if gap[0] < x < gap[1]]
        if cuts and not any(gap[0] < x < gap[1] for x in sides):
            sides.append(min(cuts, key=lambda x: abs(x - (gap[0] + gap[1]) / 2)))
    # A bottom cut between two words of that line, with no side between them, is one where a border is drawn upright
    # there across the line: headings set close together under a label, in one segment, each in a cell of its own.
    words = sorted(header[-1].words, key=lambda w: w.box.x0)
    across = _uprights_across(page, _middle(header[-1]))
    for a, b in zip(words, words[1:]):
        if not any(a.box.x1 < x < b.box.x0 for x in sides):
            sides += [x for x in lower if a.box.x1 < x < b.box.x0 and any(abs(x - z) <= SNAP for z in across)]
    # A box: a stretch of the band over which its top and its bottom each run unbroken. No end along them cuts
    # it, so where the header's words all lie in boxes, a side drawn upright inside one, from its top or from a piece
    # inside it down to its bottom, across the header's lowest line, is a side.
    middle = _middle(header[-1])
    boxes = _boxes(page, y0, y1, joined=True)
    inside = all(any(a - SNAP <= w.box.x0 and w.box.x1 <= b + SNAP for a, b in boxes)
                 for line in header for w in line.words)
    for a, b in boxes if inside else []:
        sides += [e.box.centre for e in page.edges if e.vertical and not e.white
                  and a + SNAP < e.box.centre < b - SNAP
                  and e.box.top >= y0 - SNAP and e.box.bottom >= y1 - SNAP and e.box.top + SNAP < middle]
    ends = _ends(sides)
    cells = list(zip(ends, ends[1:]))
    return _Band(y0, y1, cells) if len(cells) >= minimum_cells else None


def _boxes(page: Page, y0: float, y1: float, joined: bool = False) -> list[tuple[float, float]]:
    """The boxes of a band whose top lies `y0` down and its bottom `y1` (rule 3): the stretches over which a
    piece of border drawn along its top and one drawn along its bottom both run, left to right; with `joined`, the
    pieces along each joined where they meet (the band's top and bottom each run unbroken)."""
    def pieces(y: float) -> list[tuple[float, float]]:
        found = [(e.box.x0, e.box.x1) for e in _drawn_near(page, y - SNAP, y + SNAP)]
        return _joined(found) if joined else found
    return sorted({(max(a0, b0), min(a1, b1)) for a0, a1 in pieces(y0) for b0, b1 in pieces(y1)
                   if min(a1, b1) - max(a0, b0) > SNAP})


def _heading_cuts(header: list[_Line], drawn: list[float]) -> list[float]:
    """Where a box's cells are cut between headings (rule 3): a heading is a segment of a header line set down
    to the lowest line (its foot below that line's top) with no word of a lower line under it (a label lies above
    the lowest line, over the headings set under it); two headings side by side, the one wholly left of the other,
    with none of `drawn` between them (the band's sides, the ends of pieces of border, the sides drawn upright), are
    cut at midway across the gap between them."""
    lowest = min(w.box.top for w in header[-1].words)
    headings = []
    for n, line in enumerate(header):
        lower = [w.box for later in header[n + 1:] for w in later.words]
        headings += [s.box for s in line.segments if s.box.bottom > lowest
                     and not any(b.x0 < s.box.x1 and b.x1 > s.box.x0 for b in lower)]
    headings.sort(key=lambda b: b.x0)
    cuts = []
    for a, b in zip(headings, headings[1:]):
        if a.x1 < b.x0 and not any(a.x1 <= x <= b.x0 for x in drawn):
            cuts.append((a.x1 + b.x0) / 2)
    return cuts


def _uprights_across(page: Page, y: float) -> list[float]:
    """Where the vertical pieces of border that show and are drawn across level `y` lie, left to right."""
    return sorted(e.box.centre for e in page.edges
                  if e.vertical and not e.white and e.box.top + SNAP < y < e.box.bottom - SNAP)


def _holding(x: float, cells: list[tuple[float, float]]) -> int | None:
    """The cell whose extent holds `x`, the left one at a side two cells share; None outside them all."""
    for k, (a, b) in enumerate(cells):
        if a <= x <= b:
            return k
    return None


def _cell_of(word: Word, cells: list[tuple[float, float]]) -> int:
    """The cell a header word's centre lies in; beyond the band's outer sides, the nearest cell."""
    k = _holding(word.box.centre, cells)
    if k is None:
        k = 0 if word.box.centre < cells[0][0] else len(cells) - 1
    return k


def _spanned(word: Word, band: _Band, drawn: list[Edge], uprights: list[float]) -> list[int]:
    """The cells of the band that the cell `word` is set in lies over (rule 3): its top is the narrowest of the border
    pieces drawn above `word`, from the band's top down, spanning its centre, that lie within SNAP of the lowest of
    them; its sides, where `uprights` (the vertical pieces drawn across the word's middle) has one, are the nearest
    of them left of the word and right of it, clear of it; a cell of the band lies under it when it lies within its
    top's ends and its sides, give or take SNAP. [] when there is no such piece, or when it lies over every cell of
    the band (the band's top drawn whole, or a box drawn on it)."""
    c = word.box.centre
    pieces = [e for e in drawn if band.top - SNAP <= _level(e) <= word.box.top and e.box.x0 <= c <= e.box.x1]
    if not pieces:
        return []
    low = max(_level(e) for e in pieces)
    piece = min((e for e in pieces if abs(_level(e) - low) <= SNAP), key=lambda e: e.box.width).box
    left = max([x for x in uprights if x <= word.box.x0 + SNAP] + [piece.x0])
    right = min([x for x in uprights if x >= word.box.x1 - SNAP] + [piece.x1])
    cells = [k for k, (a, b) in enumerate(band.cells) if a >= left - SNAP and b <= right + SNAP]
    if len(cells) == len(band.cells):
        # Its top drawn whole over every cell (a box): its cell lies within the ends of the piece drawn under
        # it inside the band (a label's underline), where there is one.
        under = [e for e in drawn if word.box.bottom <= _level(e) < band.bottom - SNAP and e.box.x0 <= c <= e.box.x1]
        if under:
            low = min(_level(e) for e in under)
            bottom = min((e for e in under if abs(_level(e) - low) <= SNAP), key=lambda e: e.box.width).box
            cells = [k for k, (a, b) in enumerate(band.cells)
                     if a >= max(left, bottom.x0) - SNAP and b <= min(right, bottom.x1) + SNAP]
    return cells if len(cells) < len(band.cells) else []


@dataclass(frozen=True)
class _Drawn:
    columns: list[_Column]
    band: _Band
    labels: frozenset[int]              # the header lines that hold a label


def _drawn_columns(page: Page, header: list[_Line]) -> _Drawn | None:
    """The columns of a header set in a band of drawn cells, the band, and which of its lines hold a label (rule 3);
    None when it is set in none."""
    band = _band(page, header)
    if band is None:
        return None
    named, (x0, x1) = band, (band.cells[0][0], band.cells[-1][1])
    if any(a <= x0 + SNAP and b >= x1 - SNAP for a, b in _boxes(page, band.top, band.bottom)):
        # Drawn as one box, a piece along its top and one along its bottom: cut between its headings where
        # nothing is drawn between them, no end of a piece of border along it or inside it, no side drawn upright.
        marks = [x for e in _drawn_near(page, band.top - SNAP, band.bottom + SNAP) for x in (e.box.x0, e.box.x1)]
        marks += [e.box.centre for e in page.edges if e.vertical and not e.white
                  and e.box.top < band.bottom - SNAP and e.box.bottom > band.top + SNAP]
        cuts = _heading_cuts(header, _band_ends(band) + marks)
        ends = _ends(_band_ends(band) + [x for x in cuts if x0 + SNAP < x < x1 - SNAP])
        named = _Band(band.top, band.bottom, list(zip(ends, ends[1:])))
    cells, drawn = named.cells, _drawn(page)
    names: list[list[str]] = [[] for _ in cells]
    named_by: list[list[Word]] = [[] for _ in cells]
    labels: set[int] = set()
    for n, line in enumerate(header):
        lower = {_cell_of(w, cells) for later in header[n + 1:] for w in later.words}
        for w in line.words:
            across = _uprights_across(page, (w.box.top + w.box.bottom) / 2)
            headed = sorted(lower.intersection(_spanned(w, named, drawn, across)))
            # A label: its cell lies over two or more cells holding headings set under it, and it names each of them.
            label = len(headed) >= 2
            if label:
                labels.add(n)
            for k in headed if label else [_cell_of(w, cells)]:
                names[k].append(w.text)
                named_by[k].append(w)
    columns: list[_Column] = []
    start = cells[0][0]                         # the cells before the first one named join it
    for (a, b), parts, words in zip(cells, names, named_by):
        if parts:
            columns.append(_Column(parts, start, b, named_by=words))
            start = b
        elif columns:                           # a cell with no heading joins the column on its left
            columns[-1].x1 = start = b
    return _Drawn(columns, band, frozenset(labels))


def _under(word: Word, columns: list[_Column]) -> int | None:
    """The column whose header `word` overlaps horizontally most; None when
    it overlaps none."""
    overlaps = [c.overlap(word.box) for c in columns]
    best = max(range(len(columns)), key=lambda i: overlaps[i])
    return best if overlaps[best] > 0 else None


def _apart(a: Word, b: Word) -> float:
    """The horizontal space between two words, 0 when they overlap."""
    return max(0.0, b.box.x0 - a.box.x1, a.box.x0 - b.box.x1)


def _place(segment: Segment, columns: list[_Column], gap: float) -> list[int | None]:
    """The column of each word of `segment` (rule 5); None for a word that
    fits no column."""
    under = [_under(w, columns) for w in segment.words]
    if None not in under:
        return under
    start = segment.box.x0
    left, right = columns[0].x0 - gap, columns[-1].x1 + gap
    if columns[0].frame is not None:
        left, right = min(left, columns[0].frame[0]), max(right, columns[0].frame[1])
    if start < left or start > right:
        return under
    placed = [(w, col) for w, col in zip(segment.words, under) if col is not None]
    if not placed:
        centre = (segment.box.x0 + segment.box.x1) / 2
        nearest = min(range(len(columns)), key=lambda i: abs(columns[i].centre - centre))
        return [nearest] * len(under)
    return [col if col is not None else min(placed, key=lambda p: _apart(p[0], w))[1]
            for w, col in zip(segment.words, under)]


def _places(line: _Line, columns: list[_Column], gap: float | None) -> list[tuple[Word, int | None]]:
    """Each word of `line` with its column (rule 5), None for a word that fits no column. `gap` is None for
    columns drawn as cells: a word goes to the column whose extent holds its centre, and a line of one segment
    goes whole to the column that holds its first word's centre."""
    if gap is None:
        extents = [(c.x0, c.x1) for c in columns]
        if len(line.segments) == 1:
            col = _holding(line.words[0].box.centre, extents)
            return [(w, col) for w in line.words]
        return [(w, _holding(w.box.centre, extents)) for w in line.words]
    return [(w, col) for seg in line.segments for w, col in zip(seg.words, _place(seg, columns, gap))]


def _outer_places(page: Page, line: _Line, columns: list[_Column], gap: float | None,
                  header: list[_Line]) -> list[tuple[Word, int | None]]:
    """Place an overhanging word where the row continues past the drawn heading. A line of one segment that a side
    of the table's cells is drawn across (_parted) has each word placed by its centre, as one of several segments."""
    if gap is None and len(line.segments) == 1 and _parted(page, line, columns):
        extents = [(c.x0, c.x1) for c in columns]
        places = [(w, _holding(w.box.centre, extents)) for w in line.words]
    else:
        places = _places(line, columns, gap)
    missing = sum(k is None for _, k in places) if gap is None else 0
    if missing == 0 or missing == len(places):
        return places
    band = _band(page, header)
    if band is None:
        return places
    left, right = band.cells[0][0], band.cells[-1][1]
    upper, lower = _borders(page, line.words)
    ruled = upper is not None and lower is not None
    follows_band = ruled and upper >= band.bottom - SNAP and all(
        _across(page, y, left, right) for y in (upper, lower)
    )
    near = min(BAND_REACH, _gap(header))

    def assign(word: Word, k: int | None) -> int | None:
        if k is not None:
            return k
        x = word.box.centre
        lo, hi = min(left, x), max(right, x)
        if follows_band and all(_across(page, y, lo, hi) for y in (upper, lower)):
            return 0 if x < left else len(columns) - 1
        if ruled and not follows_band:
            return None
        edge = left if x < left else right
        if abs(word.box.x0 - edge) > near:
            return None
        if any(e.vertical and not e.white and min(x, edge) + SNAP < e.box.centre < max(x, edge) - SNAP
               and e.box.top <= word.box.top + SNAP and e.box.bottom >= word.box.bottom - SNAP
               for e in page.edges):
            return None
        return 0 if x < left else len(columns) - 1

    return [(word, assign(word, k)) for word, k in places]


def _ruled(page: Page, above: _Line, line: _Line) -> bool:
    """Whether `line` is a row of the grid the line above it is drawn in (rule 4): each lies between a border drawn
    above it and one drawn under it (rule 3), and the border under the line above is the one above `line`."""
    a0, a1 = _borders(page, above.words)
    b0, b1 = _borders(page, line.words)
    return None not in (a0, a1, b0, b1) and abs(a1 - b0) <= SNAP


def _top(line: _Line) -> float:
    return min(w.box.top for w in line.words)


def _directly_under(above: _Line, line: _Line) -> bool:
    """Whether `line` is set directly under `above`, no blank line between: its top lies within half a line pitch
    (LINE_PITCH of its type size) of the foot of `above`."""
    return _top(line) - above.bottom <= LINE_PITCH * line.size / 2


def _drawn_between(page: Page, above: _Line, line: _Line, x0: float, x1: float) -> bool:
    """Whether a border that shows is drawn between the two lines (from the foot of `above` to the top of `line`,
    give or take SNAP) over any of x0..x1."""
    return any(above.bottom - SNAP <= _level(e) <= _top(line) + SNAP and e.box.x0 < x1 and e.box.x1 > x0
               for e in _drawn(page))


def _continued(page: Page, lines: list[_Line], i: int, end: int) -> bool:
    """Whether lines[i], a bold line of one segment, goes on with the table's rows (rule 4): it is set directly under
    the line above it (_directly_under) with no border drawn between them over it, its first word starts within SNAP
    of where a segment of a line of the table's body starts (lines[end:i]: a wrapped cell's second line, a label
    under its block's value, an ellipsis under the rows) or, in type no larger than the line above's, it ends where
    the cells over it end (_flush_right: a figure set flush right under its record's), and the line under it, if any,
    starts no table."""
    line, above = lines[i], lines[i - 1]
    box = line.segments[0].box
    return (not above.bold and _directly_under(above, line)
            and not _drawn_between(page, above, line, box.x0, box.x1)
            and (any(abs(segment.box.x0 - box.x0) <= SNAP for row in lines[end:i] for segment in row.segments)
                 or (_no_larger(line.words, above.words) and _flush_right(box, lines[end:i])))
            and (i + 1 == len(lines) or not _starts(page, lines, i + 1)))


def _bold_row(lines: list[_Line], end: int, i: int, columns: list[_Column], gap: float | None) -> bool:
    """Whether lines[i], a bold line of two segments or more under the table's rows (lines[end:i]), is a row of the
    table and not a new table's header (rule 4): it is set directly under the line above it (_directly_under);
    no all-bold line is set under it closer than it is set under the line above (a header's next line); each of its
    words fits a column (rule 5) and no two of its segments share one; it fills fewer columns than the table has;
    and a cell of it ends within SNAP of where the cell in its column of the line above ends: a day's total under
    the day's rows, its figure set flush with theirs."""
    line, above = lines[i], lines[i - 1]
    if i <= end or not _directly_under(above, line):
        return False
    under = lines[i + 1] if i + 1 < len(lines) else None
    if under is not None and under.bold and under.bottom - line.bottom < line.bottom - above.bottom - SNAP:
        return False                            # a bold line set closer under it than rows are: a header's next line
    column = {id(word): col for word, col in _places(line, columns, gap)}
    owner: dict[int, int] = {}
    for k, segment in enumerate(line.segments):
        for word in segment.words:
            col = column.get(id(word))
            if col is None or owner.setdefault(col, k) != k:
                return False
    cells = _cells(line, columns, gap)
    if not cells or len(cells) >= len(columns):
        return False
    over = _cells(above, columns, gap)
    return any(abs(cells[k].x1 - over[k].x1) <= SNAP for k in cells.keys() & over.keys())


def _flush_right(box: Box, body: list[_Line]) -> bool:
    """Whether a segment set at `box` ends where the cells over it end: of the segments of the table's body lines
    (`body`) that lie over it (overlapping it horizontally), one at least, and half at least, end within SNAP of where
    it ends: a value set flush right in its column, under the column's values."""
    lying = [segment for row in body for segment in row.segments
             if segment.box.x0 < box.x1 and segment.box.x1 > box.x0]
    ending = sum(abs(segment.box.x1 - box.x1) <= SNAP for segment in lying)
    return ending >= 1 and 2 * ending >= len(lying)


def _row(line: _Line, columns: list[_Column], gap: float | None) -> bool:
    """Whether `line`, under a group's heading, is a row of the table (rule 4): two segments or more, no header row,
    each of its words fitting a column (rule 5)."""
    return (len(line.segments) >= 2 and not line.header
            and all(col is not None for _, col in _places(line, columns, gap)))


def _colon_heading(page: Page, lines: list[_Line], i: int, end: int, columns: list[_Column],
                   gap: float | None) -> bool:
    """Whether lines[i], a line ending in a colon, heads a block of the table's rows (rule 4, "Officials:"): it is
    bold, set apart from the line above (not _directly_under it), no border is drawn between them
    over it nor between it and the line under it over either, and the line under it shares a left or right edge
    with a line of the table's body above it (lines[end:i]) in three cells or more, half its cells or more."""
    line, above, under = lines[i], lines[i - 1], lines[i + 1]
    box = line.segments[0].box
    return (line.bold and not _directly_under(above, line)
            and not _drawn_between(page, above, line, box.x0, box.x1)
            and not _drawn_between(page, line, under, min(box.x0, under.segments[0].box.x0),
                                   max(box.x1, under.segments[-1].box.x1))
            and any(_aligned_cells(_cells(under, columns, gap), _cells(row, columns, gap), 3)
                    for row in lines[end:i]))


def _parted(page: Page, line: _Line, columns: list[_Column]) -> bool:
    """Whether, under a table drawn as cells, a side of its cells is drawn across `line` between two of its words
    (rule 4, rule 5): a vertical piece of border that shows, drawn across the line's middle within SNAP of where two
    columns meet, clear of the words on both sides of it. The words then lie in cells of their own."""
    sides = [c.x0 for c in columns[1:]]
    across = [x for x in _uprights_across(page, _middle(line)) if any(abs(x - z) <= SNAP for z in sides)]
    words = sorted(line.words, key=lambda w: w.box.x0)
    return any(a.box.x1 <= x <= b.box.x0 for a, b in zip(words, words[1:]) for x in across)


def _group(page: Page, lines: list[_Line], i: int, columns: list[_Column], gap: float | None, end: int) -> bool:
    """Whether lines[i] is a group's heading, a row of the table (rule 4): a line of one segment, or under a table
    drawn as cells a line whose words all lie in its first column; in plain type, it runs on past the first column;
    it does not finish with a colon unless it heads a block of rows (_colon_heading), it starts in column one, and
    the line under it is a row of the table or a group's heading in plain type. An unruled bold segment inside a
    later column can head two closely spaced rows. lines[end:] is the table's body."""
    line = lines[i]
    if i + 1 == len(lines) or (line.words[-1].text.endswith(":")
                               and not _colon_heading(page, lines, i, end, columns, gap)):
        return False
    if len(line.segments) > 1 and (gap is not None or any(col != 0 for _, col in _places(line, columns, gap))):
        return False
    if gap is None and _parted(page, line, columns):
        return False
    start, first = line.segments[0].box.x0, columns[0]
    under = lines[i + 1]
    if not first.x0 - WORD_GAP_EM * line.size <= start <= first.x1:
        if (not line.bold or len(line.segments) != 1 or i + 2 >= len(lines)
                or not first.x1 < start <= columns[-1].x1
                or not any(column.x0 <= start <= column.x1 for column in columns[1:])):
            return False
        after = lines[i + 2]
        heading_gap = under.bottom - line.bottom
        row_pitch = after.bottom - under.bottom
        pitch_limit = 2 * min(heading_gap, LINE_PITCH * max(under.size, after.size)) + SNAP
        return (line.bottom <= min(word.box.top for word in under.words)
                and heading_gap - SNAP <= row_pitch <= pitch_limit
                and _row(under, columns, gap) and _row(after, columns, gap)
                and _borders(page, line.words) == (None, None))
    # In plain type, it runs on past the first column: past its cell's side, or, read by its words, past where the
    # second column's header starts.
    if not line.bold and line.words[-1].box.x1 <= (first.x1 if gap is None else columns[1].x0):
        return False
    return _row(under, columns, gap) or (not under.bold and _group(page, lines, i + 1, columns, gap, end))


def _running(line: _Line, columns: list[_Column]) -> bool:
    """Whether `line`, under a table drawn as cells, is running text under it (rule 4): a line of one segment
    wider than NOTE_WIDTH of the table, alone on its printed line (no table set beside it shares the line)."""
    return (len(line.segments) == 1 and not line.beside
            and line.segments[0].box.width > NOTE_WIDTH * (columns[-1].x1 - columns[0].x0))


def _gap(header: list[_Line]) -> float:
    """The column gap: the narrowest space between two neighbouring segments
    of one header line, over the lines of two or more segments (the header
    row is one)."""
    return min(b.box.x0 - a.box.x1 for line in header
               for a, b in zip(line.segments, line.segments[1:]))


def _trimmed(page: Page, lines: list[_Line], first: int, start: int, end: int) -> int:
    """Where the header lines[first:end] around the header row lines[start] ends, drawn in a band (rule 2): at the
    first line k under the header row such that lines[first:k] are drawn in a band and every word from lines[k] on lies
    under its bottom border and within its outer sides; those lines are rows. `end` when there is none."""
    for k in range(start + 1, end):
        band = _band(page, lines[first:k])
        if band is None:
            continue
        # Under the bottom border: a piece of it drawn over the word, the word's top no more than SNAP above it.
        bottom = [e.box for e in _drawn(page) if abs(_level(e) - band.bottom) <= SNAP]
        if all(w.box.top >= band.bottom - SNAP and any(b.x0 < w.box.x1 and b.x1 > w.box.x0 for b in bottom)
               and band.cells[0][0] <= w.box.x0 and w.box.x1 <= band.cells[-1][1]
               for line in lines[k:end] for w in line.words):
            return k
    return end


def _joined(pieces: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """Join consecutive pieces of a border where their ends meet within SNAP."""
    runs: list[tuple[float, float]] = []
    for a, b in sorted(pieces):
        if runs and a <= runs[-1][1] + SNAP:
            runs[-1] = (runs[-1][0], max(runs[-1][1], b))
        else:
            runs.append((a, b))
    return runs


def _across(page: Page, y: float, x0: float, x1: float) -> bool:
    """Whether joined pieces along level `y` span x0..x1, give or take SNAP."""
    pieces = ((e.box.x0, e.box.x1) for e in _drawn_near(page, y - SNAP, y + SNAP))
    return any(a <= x0 + SNAP and b >= x1 - SNAP for a, b in _joined(pieces))


def _above(page: Page, lines: list[_Line], first: int, start: int, end: int) -> int:
    """Where the header lines[first:end] around the header row lines[start] ends when the lines under the header row
    are drawn in a band of their own and the header row is set over it (rule 2): at the first line k under the header
    row such that lines[k:end] are drawn in a band (rule 3) whose top border runs unbroken across it, every word of
    lines[first:k] lies over that border (its foot no more than SNAP under it, within the band's outer sides), and no
    border is drawn above them (rule 3). `end` when there is no such line."""
    for k in range(start + 1, end):
        band = _band(page, lines[k:end])
        if band is None:
            continue
        left, right = band.cells[0][0], band.cells[-1][1]
        upper = [w for line in lines[first:k] for w in line.words]
        if (_across(page, band.top, left, right) and _borders(page, upper)[0] is None
                and all(w.box.bottom <= band.top + SNAP and left <= w.box.x0 and w.box.x1 <= right for w in upper)):
            return k
    return end


def _inside_band(line: _Line, band: _Band) -> bool:
    left, right = band.cells[0][0], band.cells[-1][1]
    return all(left - SNAP <= w.box.x0 and w.box.x1 <= right + SNAP
               and band.top - SNAP <= w.box.top and w.box.bottom <= band.bottom + SNAP
               for w in line.words)


def _fill_header_band(page: Page, lines: list[_Line], first: int, end: int,
                      drawn: _Drawn) -> tuple[int, _Drawn]:
    band = drawn.band
    if end == len(lines) or not _inside_band(lines[end], band):
        return end, drawn
    left, right = band.cells[0][0], band.cells[-1][1]
    if not (_across(page, band.top, left, right) and _across(page, band.bottom, left, right)):
        return end, drawn
    last = end + 1
    while last < len(lines) and _inside_band(lines[last], band):
        last += 1
    if last == len(lines) or min(w.box.top for w in lines[last].words) - band.bottom > LINE_PITCH * lines[last].size:
        return end, drawn
    whole = _drawn_columns(page, lines[first:last])
    if whole is None or not _row(lines[last], whole.columns, None):
        return end, drawn
    return last, whole


def _band_ends(band: _Band) -> list[float]:
    return [band.cells[0][0]] + [right for _, right in band.cells]


def _header_box(page: Page, lines: list[_Line], first: int, end: int) -> tuple[int, _Drawn] | None:
    for middle in range(end, len(lines)):
        under = lines[middle]
        if min(w.box.top for w in under.words) - lines[end - 1].bottom > BAND_REACH:
            break
        if not under.header:
            continue
        upper_lines = lines[first:middle]
        upper = _band(page, upper_lines)
        if upper is None:
            continue
        _, last = _header_block(page, lines, middle, middle)
        last = _trimmed(page, lines, middle, middle, last)
        lower = _band(page, lines[middle:last])
        if lower is None or abs(lower.top - upper.bottom) > SNAP:
            continue
        above = _band_ends(upper)
        below = _band_ends(lower)
        left, right = above[0], above[-1]
        if (left <= below[0] + SNAP and right >= below[-1] - SNAP
                or not all(any(abs(x - y) <= SNAP for y in below) for x in (left, right))
                or not any(abs(x - y) <= SNAP for x in above[1:-1] for y in below[1:-1])
                or not all(_inside_band(line, upper) for line in upper_lines)
                or not any(w.box.centre < left - SNAP or w.box.centre > right + SNAP
                           for line in lines[middle:last] for w in line.words)
                or not _across(page, upper.top, left, right)
                or not _across(page, lower.top, below[0], below[-1])
                or not _across(page, lower.bottom, below[0], below[-1])):
            continue
        together = _drawn_columns(page, lines[first:last])
        if together is not None and last < len(lines) and _row(lines[last], together.columns, None):
            return last, together
    return None


def _header_levels(page: Page, lines: list[_Line], first: int) -> tuple[int, _Drawn] | None:
    """Successive touching header levels whose cells retain their edges as they subdivide."""
    start = first
    previous = None
    levels = 0
    while start < len(lines) and lines[start].header:
        band = _band(page, [lines[start]])
        if band is None:
            break
        ends = _band_ends(band)
        if not (_across(page, band.top, ends[0], ends[-1]) and _across(page, band.bottom, ends[0], ends[-1])):
            break
        if previous is not None:
            prior = _band_ends(previous)
            if (abs(previous.bottom - band.top) > SNAP or abs(prior[0] - ends[0]) > SNAP
                    or abs(prior[-1] - ends[-1]) > SNAP
                    or not all(any(abs(x - y) <= SNAP for y in ends) for x in prior)):
                break
        last = start + 1
        while last < len(lines) and _inside_band(lines[last], band):
            last += 1
        levels += 1
        if levels >= 3 and len(band.cells) > len(previous.cells) and last < len(lines):
            together = _drawn_columns(page, lines[first:last])
            if (together is not None and any(n < start - first for n in together.labels)
                    and all(_inside_band(line, together.band) for line in lines[first:last])
                    and min(w.box.top for w in lines[last].words) - band.bottom <= LINE_PITCH * lines[last].size
                    and _row(lines[last], together.columns, None)):
                return last, together
        start = last
        previous = band
    return None


def _same_cuts(a: list[float], b: list[float]) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= SNAP for x, y in zip(a, b))


def _subheadings_before_gap(page: Page, lines: list[_Line], first: int, end: int,
                            drawn: _Drawn) -> _Drawn | None:
    """A plain line in the last band of a closed header, above a break in the grid's vertical sides."""
    if end != first + 1 or end + 1 >= len(lines) or any(w.bold for w in lines[end].words):
        return None
    labels, values, row = lines[first:end + 2]
    above = drawn.band
    below, body = _band(page, [values]), _band(page, [row])
    if (below is None or body is None or abs(below.top - above.bottom) > SNAP
            or not SNAP < body.top - below.bottom <= BAND_REACH):
        return None
    ends = _band_ends(above)
    if not (_same_cuts(ends, _band_ends(below)) and _same_cuts(ends, _band_ends(body))):
        return None
    left, right = ends[0], ends[-1]
    if any(e.vertical and not e.white and left - SNAP <= e.box.centre <= right + SNAP
           and e.box.top < body.top - SNAP and e.box.bottom > below.bottom + SNAP for e in page.edges):
        return None
    for band in (above, below, body):
        if not (_across(page, band.top, left, right) and _across(page, band.bottom, left, right)
                and all(any(abs(x - y) <= SNAP for y in _sides(page, band.top, band.bottom)) for x in ends)):
            return None
    align = sorted(s.box.centre for s in labels.segments)
    sublabels = sorted(s.box.centre for s in values.segments)
    if len(align) != len(above.cells) or not _same_cuts(align, sublabels):
        return None
    together = _drawn_columns(page, [labels, values])
    return together if together is not None and _row(row, together.columns, None) else None


def _mixed_subheadings(upper: _Band, lower: _Band, line: _Line) -> bool:
    """A band of mixed subheadings keeps the upper edges and labels its subdivisions in bold, with one exception per cell."""
    upper_ends = [upper.cells[0][0]] + [b for _, b in upper.cells]
    lower_ends = [lower.cells[0][0]] + [b for _, b in lower.cells]
    if (len(lower_ends) <= len(upper_ends)
            or abs(upper_ends[0] - lower_ends[0]) > SNAP
            or abs(upper_ends[-1] - lower_ends[-1]) > SNAP
            or any(all(abs(x - y) > SNAP for y in lower_ends) for x in upper_ends[1:-1])):
        return False
    bold_cells = {_holding(w.box.centre, lower.cells) for w in line.words if w.bold}
    return all(sum(i not in bold_cells for i, (a, b) in enumerate(lower.cells) if left <= (a + b) / 2 <= right) <= 1
               for left, right in upper.cells)


def _stub_header(page: Page, lines: list[_Line], first: int) -> tuple[int, _Drawn, _Band, float] | None:
    """Grouped headings whose grid adds an unlabelled row-heading cell below them."""
    line = lines[first]
    if len(line.segments) < 2:
        return None
    upper = _band(page, [line])
    if upper is None or len(line.segments) != len(upper.cells) or (
            first and _inside_band(lines[first - 1], upper)):
        return None
    middle = first
    while middle < len(lines) and _inside_band(lines[middle], upper):
        parts = lines[middle].segments
        if len(parts) != len(upper.cells) or any(
                seg.box.x0 < left - SNAP or seg.box.x1 > right + SNAP
                for seg, (left, right) in zip(parts, upper.cells)):
            return None
        middle += 1
    if middle == first or middle + 2 >= len(lines):
        return None
    lower = _band(page, [lines[middle]])
    if (lower is None or not _same_extent(upper, lower) or abs(upper.bottom - lower.top) > SNAP
            or not _inside_band(lines[middle], lower)):
        return None
    cuts = _band_ends(lower)
    if (any(not any(abs(x - y) <= SNAP for y in cuts) for x in _band_ends(upper))
            or any(sum(left - SNAP <= a and b <= right + SNAP for a, b in lower.cells) < 2
                   for left, right in upper.cells)
            or len({_holding(w.box.centre, lower.cells) for w in lines[middle].words}) != len(lower.cells)):
        return None
    rows = lines[middle + 1:middle + 3]
    bands = [_band(page, [row]) for row in rows]
    first_row, next_row = bands
    if (first_row is None or next_row is None
            or abs(lower.bottom - first_row.top) > SNAP or abs(first_row.bottom - next_row.top) > SNAP
            or not _same_cuts(_band_ends(first_row), _band_ends(next_row))
            or not _same_cuts(_band_ends(first_row)[1:], cuts)):
        return None
    left, stub = first_row.cells[0]
    right = cuts[-1]
    if any(not _inside_band(row, band)
           or not any(left <= w.box.centre < stub - SNAP for w in row.words)
           or not any(stub + SNAP < w.box.centre <= right for w in row.words)
           for row, band in zip(rows, bands)):
        return None
    for band in (upper, lower, *bands):
        a, b = band.cells[0][0], band.cells[-1][1]
        if not all(_across(page, y, a, b) for y in (band.top, band.bottom)):
            return None
    vertical = [e.box for e in page.edges if e.vertical and not e.white]
    closed = min(_upright_end(vertical, x, first_row.top) for x in (left, right))
    if closed < next_row.bottom - SNAP or not _across(page, closed, left, right):
        return None
    together = _drawn_columns(page, lines[first:middle + 1])
    if (together is None or len(together.columns) != len(lower.cells)
            or not all(k in together.labels for k in range(middle - first))):
        return None
    together.columns[0].x0 = left
    body_band = _Band(together.band.top, together.band.bottom, first_row.cells)
    return middle + 1, together, body_band, closed


def _group_band(page: Page, title: _Line, values: _Line, headings: _Line) -> _Band | None:
    """A drawn group title and an aligned line of bold data beneath it."""
    if len(title.segments) != 1 or not title.bold or not values.bold or values.size <= headings.size:
        return None
    anchors = [seg.box.x0 for seg in headings.segments]
    if (abs(title.segments[0].box.x0 - anchors[0]) > SNAP
            or any(all(abs(seg.box.x0 - x) > SNAP for x in anchors) for seg in values.segments)):
        return None
    band = _band(page, [title])
    if (band is None or title.segments[0].box.x1 <= band.cells[0][1] + SNAP
            or not -SNAP <= min(w.box.top for w in values.words) - band.bottom <= SNAP * 2):
        return None
    left, right = band.cells[0][0], band.cells[-1][1]
    if _across(page, band.top, left, right) and _across(page, band.bottom, left, right):
        return band
    return None


def _grouped_header(page: Page, lines: list[_Line], start: int) -> _Band | None:
    if start + 2 >= len(lines):
        return None
    header, title, values = lines[start:start + 3]
    band = _group_band(page, title, values, header)
    if band is None or len(header.segments) != len(band.cells):
        return None
    upper, lower = _borders(page, header.words)
    if (upper is None and lower is not None and abs(lower - band.top) <= SNAP
            and all(a <= seg.box.x0 and seg.box.x1 <= b for seg, (a, b) in zip(header.segments, band.cells))):
        return band
    return None


def _header(page: Page, lines: list[_Line], start: int,
            floor: int) -> tuple[int, int, list[_Column], float | None]:
    """The column header around the header row lines[start] (rule 2, rule 3): the index of its first line and of the
    first line under it, its columns, and the column gap (None for a header drawn as cells, whose words are placed by
    the cells' extents). Lines before `floor` belong to an earlier table."""
    stub = _stub_header(page, lines, start)
    if stub is not None:
        end, drawn, _, _ = stub
        return start, end, _reaching(page, drawn.columns), None
    if _grouped_header(page, lines, start) is not None:
        heading = [lines[start]]
        return start, start + 1, _columns(heading, page=page), _gap(heading)
    first, end = _header_block(page, lines, start, floor)
    end = _above(page, lines, first, start, end)
    end = _trimmed(page, lines, first, start, end)
    box = _header_box(page, lines, first, end) or _header_levels(page, lines, first)
    if box is not None:
        last, combined = box
        return first, last, _reaching(page, combined.columns), None
    drawn = _drawn_columns(page, lines[first:end])
    if drawn is None:
        return (first, end, _columns(lines[first:end], wrapped=isinstance(page, _Panel), page=page),
                _gap(lines[first:end]))
    end, drawn = _fill_header_band(page, lines, first, end, drawn)
    before_gap = _subheadings_before_gap(page, lines, first, end, drawn)
    if before_gap is not None:
        return first, end + 1, _reaching(page, before_gap.columns), None
    # A header row directly under it, in a band whose top is this band's bottom: when, read as one header, this
    # one's lines hold labels over the other's columns, it is a row of labels, the top level of one header.
    if end < len(lines) and any(w.bold for w in lines[end].words):
        below = end + 1
        if lines[end].header:
            _, below = _header_block(page, lines, end, end)
            below = _trimmed(page, lines, end, end, below)
        under = _band(page, lines[end:below])
        if (under is not None and abs(under.top - drawn.band.bottom) <= SNAP
                and (lines[end].header or _mixed_subheadings(drawn.band, under, lines[end]))):
            both = _drawn_columns(page, lines[first:below])
            if both is not None and any(n < end - first for n in both.labels):
                return first, below, _reaching(page, both.columns), None
    return first, end, _reaching(page, drawn.columns), None


def _reaching(page: Page, columns: list[_Column]) -> list[_Column]:
    """The columns of a header drawn as cells, on a side of tables set side by side (rule 8): its first column
    reaches leftwards as far as the gap's middle on its left, its last rightwards as far as the one on its right."""
    if isinstance(page, _Side):
        if page.lo > -math.inf:
            columns[0].x0 = min(columns[0].x0, page.lo)
        if page.hi < math.inf:
            columns[-1].x1 = max(columns[-1].x1, page.hi)
    return columns


def _boxed(page: Page, header: list[_Line]) -> bool:
    """Whether `header` is set in one closed box (rule 4): a border drawn above it and one under it (rule 3), and a
    side drawn from one to the other at their left ends, left of its words, and one at their right ends, right of
    them, each within SNAP of both ends."""
    words = [w for line in header for w in line.words]
    y0, y1 = _borders(page, words)
    if y0 is None or y1 is None:
        return False
    x0, x1 = min(w.box.x0 for w in words), max(w.box.x1 for w in words)
    over = [e for e in _drawn(page) if e.box.x0 < x1 and e.box.x1 > x0]
    borders = [[e.box for e in over if abs(_level(e) - y) <= SNAP] for y in (y0, y1)]
    lefts, rights = [min(b.x0 for b in pieces) for pieces in borders], [max(b.x1 for b in pieces) for pieces in borders]
    sides = [e.box.centre for e in page.edges if e.vertical and not e.white
             and e.box.top <= y0 + SNAP and e.box.bottom >= y1 - SNAP]
    return (any(x <= x0 and all(abs(x - end) <= SNAP for end in lefts) for x in sides)
            and any(x >= x1 and all(abs(x - end) <= SNAP for end in rights) for x in sides))


def _sides(page: Page, top: float, bottom: float) -> list[float]:
    """Where the vertical sides drawn from `top` down to `bottom`, give or take SNAP, lie, left to right; a side drawn
    in white does not show and is not looked at."""
    return sorted(e.box.centre for e in page.edges if e.vertical and not e.white
                  and e.box.top <= top + SNAP and e.box.bottom >= bottom - SNAP)


def _title(page: Page, lines: list[_Line], k: int) -> bool:
    """Whether lines[k] is a title band (rule 4): a bold line drawn in one cell as wide as the header band drawn
    directly under it. The line under it is a header row drawn in a band (rule 3) whose top border is the border drawn
    under lines[k]; the borders drawn above and under lines[k] (rule 3) each run unbroken across that band, from its
    left outer side to its right; no side is drawn from one to the other between those sides; and the band draws a
    side between two segments of its header row."""
    line = lines[k]
    if not line.bold or k + 1 == len(lines) or not lines[k + 1].header:
        return False
    top, bottom = _borders(page, line.words)
    under = _band(page, [lines[k + 1]])
    if top is None or bottom is None or under is None or abs(under.top - bottom) > SNAP:
        return False
    left, right = under.cells[0][0], under.cells[-1][1]
    if not (_across(page, top, left, right) and _across(page, bottom, left, right)):
        return False
    if any(left + SNAP < x < right - SNAP for x in _sides(page, top, bottom)):
        return False
    segments = lines[k + 1].segments
    return any(a.box.x1 < x < b.box.x0 for x in _sides(page, under.top, under.bottom)
               for a, b in zip(segments, segments[1:]))


def _centred_preamble(page: Page, lines: list[_Line], i: int) -> bool:
    """A centred information line within the stacked title above a drawn table."""
    if i < 2 or i + 4 >= len(lines) or len(lines[i].segments) < 4:
        return False
    if any(len(lines[k].segments) != 1 for k in (i - 2, i - 1, i + 1, i + 2)):
        return False
    if not all(lines[k].bold for k in (i - 2, i - 1, i + 2)):
        return False
    if any(abs((line.segments[0].box.x0 + line.segments[-1].box.x1) / 2 - page.width / 2) > SNAP
           for line in lines[i - 2:i + 3]):
        return False
    if (_borders(page, [w for line in lines[i - 2:i + 3] for w in line.words]) != (None, None)
            or not lines[i + 3].paired_fields or not lines[i + 4].header):
        return False
    band = _band(page, [lines[i + 4]])
    return band is not None and 0 <= band.top - lines[i + 3].bottom <= BAND_REACH


def _alternating_strip(page: Page, lines: list[_Line], first: int) -> bool:
    """Two peers in a compact grid, using complementary cells beside a shared row label."""
    upper, label, lower = lines[first:first + 3]
    if (len(label.segments) != 1 or len(upper.words) < 3 or len(lower.words) < 3
            or label.segments[0].box.x1 > min(upper.segments[0].box.x0, lower.segments[0].box.x0)):
        return False
    a, b = _band(page, [upper]), _band(page, [lower])
    if (a is None or b is None or len(a.cells) < 6 or abs(a.bottom - b.top) > SNAP
            or not _same_cuts(_band_ends(a), _band_ends(b))):
        return False
    left, label_right = a.cells[0]
    name_right, right = a.cells[1][1], a.cells[-1][1]
    widths = [r - l for l, r in a.cells[2:]]
    if (max(widths) - min(widths) > SNAP or name_right - label_right <= 2 * max(widths)
            or label_right - left > 2 * max(widths)
            or not all(left <= w.box.x0 < w.box.x1 <= label_right for w in label.words)
            or not min(w.box.top for w in label.words) < a.bottom < label.bottom
            or _across(page, a.bottom, left, label_right)):
        return False
    occupied = [{_holding(w.box.centre, a.cells) for w in row.words} for row in (upper, lower)]
    if occupied[0] & occupied[1] != {1} or occupied[0] | occupied[1] != set(range(1, len(a.cells))):
        return False
    vertical = [e.box for e in page.edges if e.vertical and not e.white]
    return (all(_across(page, y, left, right) for y in (a.top, b.bottom))
            and _across(page, a.bottom, label_right, right)
            and all(_upright_end(vertical, side, a.top) >= b.bottom - SNAP for side in (left, right)))


def _strip_contains(page: Page, lines: list[_Line], i: int) -> bool:
    return any(_alternating_strip(page, lines, k) for k in (i - 2, i)
               if 0 <= k < len(lines) - 2)


def _starts(page: Page, lines: list[_Line], i: int) -> bool:
    """Whether the printed line starts a table (rules 2 and 4)."""
    line = lines[i]
    return ((line.header and not _standalone_fields(page, line) and not _title(page, lines, i)
             and not _centred_preamble(page, lines, i) and not _strip_contains(page, lines, i))
            or _stub_header(page, lines, i) is not None)


def _titled(lines: list[_Line], first: int, end: int, columns: list[_Column], gap: float | None) -> bool:
    """Whether the header lines[first:end], under which no row is read and no line left out, reads as a title or a
    label (rule 4): a word of it ends in a colon, or it is read from its words (`gap` is not None) and has
    TITLE_COLUMNS columns or fewer or the line under it is a header row or paired fields."""
    if any(w.text.endswith(":") for line in lines[first:end] for w in line.words):
        return True
    return gap is not None and (len(columns) <= TITLE_COLUMNS
                                or (end < len(lines) and (lines[end].header or lines[end].paired_fields)))


def _same_extent(a: _Band, b: _Band) -> bool:
    return (abs(a.cells[0][0] - b.cells[0][0]) <= SNAP
            and abs(a.cells[-1][1] - b.cells[-1][1]) <= SNAP)


def _bold_cell(page: Page, lines: list[_Line], i: int, end: int, grid: _Grid | None,
               columns: list[_Column]) -> bool:
    """A bold cell can be in a shallow ruled band, drawn in the grid's frame or across the grid, or bracketing a row of
    other cells."""
    line = lines[i]
    box = line.segments[0].box
    cells = [(col.x0, col.x1) for col in columns]
    cell = _holding(box.centre, cells)
    if (cell in (None, 0) or line.words[-1].text.endswith(":")
            or box.x0 < cells[cell][0] - SNAP or box.x1 > cells[cell][1] + SNAP):
        return False
    own = _band(page, [line])
    if (own is not None and own.bottom - own.top <= LINE_PITCH * line.size and grid is not None
            and (grid.encloses(line) or (abs(own.cells[0][0] - grid.left) <= SNAP
                                         and abs(own.cells[-1][1] - grid.right) <= SNAP
                                         and all(_across(page, y, grid.left, grid.right) for y in (own.top, own.bottom))))):
        return True
    for step in (-1, 1):
        middle, other = i + step, i + 2 * step
        if not end <= other < len(lines):
            continue
        row, singleton = lines[middle], lines[other]
        if not singleton.bold or len(singleton.segments) != 1 or not _row(row, columns, None):
            continue
        opposite = singleton.segments[0].box
        if (opposite.x0 < cells[cell][0] - SNAP or opposite.x1 > cells[cell][1] + SNAP
                or cell in {col for _, col in _places(row, columns, None)}):
            continue
        row_top = min(w.box.top for w in row.words)
        if all(min(box.bottom, row.bottom) - max(box.top, row_top) > SNAP for box in (box, opposite)):
            return True
    return False


def _centred_continuation(page: Page, first: _Line, between: _Line, following: _Line,
                          columns: list[_Column]) -> bool:
    """A centred cell can wrap across another printed baseline from the other columns."""
    if any(len(line.segments) != 1 or len(line.words) < 2 or any(w.bold for w in line.words)
           for line in (first, following)) or not _row(between, columns, None):
        return False
    a, b = first.segments[0].box, following.segments[0].box
    if (abs(a.centre - b.centre) > SNAP or a.x0 + SNAP >= b.x0 or b.x1 + SNAP >= a.x1
            or b.bottom - a.bottom > LINE_PITCH * following.size):
        return False
    top = min(w.box.top for w in between.words)
    if any(min(box.bottom, between.bottom) - max(box.top, top) <= SNAP for box in (a, b)):
        return False
    cells = [(col.x0, col.x1) for col in columns]
    cell = _holding(a.centre, cells)
    if (cell is None or a.x0 < cells[cell][0] - SNAP or a.x1 > cells[cell][1] + SNAP
            or cell in {col for _, col in _places(between, columns, None)}):
        return False
    upper, _ = _borders(page, following.words)
    return upper is None or upper <= a.top + SNAP


def _uprights(edges: list[Box], x: float) -> list[tuple[float, float]]:
    return _joined((b.top, b.bottom) for b in edges if abs(b.centre - x) <= SNAP)


def _upright_end(edges: list[Box], x: float, y: float) -> float:
    return max((b for a, b in _uprights(edges, x) if a - SNAP <= y <= b + SNAP), default=y)


def _middle(line: _Line) -> float:
    """How far down the page the midpoint of a line lies."""
    return (min(w.box.top for w in line.words) + line.bottom) / 2


@dataclass(frozen=True)
class _Grid:
    """The grid of a table whose header is drawn in a band (rule 4): its outer sides, where its body starts (the
    band's bottom) and ends, its rules (level, left end, right end) down to the frame's end, whether its sides are
    drawn (framed), and the levels of the borders drawn across its frame."""
    left: float
    right: float
    top: float
    bottom: float
    rules: tuple[tuple[float, float, float], ...]
    framed: bool
    reach: float                        # where the frame ends, its sides drawn down from the band; bottom unframed
    cells: list[tuple[float, float]]    # the band's
    closing: tuple[float, ...]          # the levels of the borders drawn across the frame, down to its end
    values: tuple[Box, ...] = ()        # the cells filled to show a value under the band: each within one of its cells

    def within(self, line: _Line) -> bool:
        """Whether the line lies between the grid's outer sides, give or take SNAP."""
        return all(self.left - SNAP <= w.box.x0 and w.box.x1 <= self.right + SNAP for w in line.words)

    def encloses(self, line: _Line) -> bool:
        """Whether the frame encloses the line, a line under the header: it lies between the grid's sides and over a
        border drawn across the frame."""
        return self.within(line) and any(y >= line.bottom - SNAP for y in self.closing)

    def framed_in(self, line: _Line) -> bool:
        """Whether the line lies in the frame: under the body's top, over the frame's end, between its sides."""
        return (self.top - SNAP <= min(w.box.top for w in line.words) and line.bottom <= self.reach + SNAP
                and self.within(line))

    def inside(self, line: _Line) -> bool:
        """Whether the line lies in the body: under its top, over its bottom, between its outer sides."""
        return (self.top - SNAP <= min(w.box.top for w in line.words) and line.bottom <= self.bottom + SNAP
                and self.within(line))

    def parted(self, record: list[_Line], line: _Line) -> tuple[float, float, float] | None:
        """The piece of border (level, left end, right end) drawn between the record read so far, `record`, and `line`, compared
        with the record's last line that the piece does not cross (a cell set across a border that does not run over
        it, a label beside its two lines, lies on neither side): over a value of either, under the midpoint of a line it
        runs over a value of and under the whole of one it does not, give or take SNAP. A value of a line is a word
        (its centre), or a cell filled to show one (`values`) whose height holds the line's middle and is no taller
        than LINE_PITCH times the line's type size. None when no piece is so drawn."""
        def over(a: float, b: float, ln: _Line) -> bool:
            middle = _middle(ln)
            return (any(a <= w.box.centre <= b for w in ln.words)
                    or any(a <= v.centre <= b and v.top - SNAP <= middle <= v.bottom + SNAP
                           and v.bottom - v.top <= LINE_PITCH * ln.size for v in self.values))

        def crosses(y: float, a: float, b: float, ln: _Line) -> bool:
            return not over(a, b, ln) and min(w.box.top for w in ln.words) + SNAP < y < ln.bottom - SNAP

        top = min(w.box.top for w in line.words)
        first = min(min(w.box.top for w in ln.words) for ln in record) - SNAP
        for y, a, b in self.rules[bisect.bisect_left(self.rules, (first,)):]:
            if y > line.bottom + SNAP:
                break
            above = next((ln for ln in reversed(record) if not crosses(y, a, b, ln)), None)
            if above is None:
                continue
            up, down = over(a, b, above), over(a, b, line)
            if ((up or down) and (y > _middle(above) if up else y >= above.bottom - SNAP)
                    and (y <= _middle(line) if down else y <= top + SNAP)):
                return y, a, b
        return None

    def rules_records(self, page: Page, lines: list[_Line]) -> bool:
        """Whether the borders part the body's lines, `lines`, into records (rule 4): into two or more, and either a
        piece drawn across only some of the grid's cells (at a level not drawn across the frame) parts two of them,
        not as a border of a band either lies wholly in (rule 3: a cell drawn around a line), so that the drawing
        rules records off beside cells they share; or the parts of several lines hold fewer than RECORD_LINES lines on
        average. Parts of more lines, all ruled across the whole grid, are sections of records, each line a record."""
        def around(ln: _Line, y: float) -> bool:
            """Whether `ln` is drawn wholly in a band (rule 3) whose top or bottom border lies at level `y`."""
            own = _band(page, [ln])
            return (own is not None and min(abs(own.top - y), abs(own.bottom - y)) <= SNAP
                    and all(own.cells[0][0] - SNAP <= w.box.x0 and w.box.x1 <= own.cells[-1][1] + SNAP
                            for w in ln.words))

        def beside(y: float, upper: _Line, lower: _Line) -> bool:
            return not (any(abs(y - z) <= SNAP for z in self.closing) or around(upper, y) or around(lower, y))

        sizes = [1]
        record = lines[:1]
        partial = False
        for line in lines[1:]:
            rule = self.parted(record, line)
            if rule is not None:
                partial = partial or beside(rule[0], record[-1], line)
                sizes.append(1)
                record = [line]
            else:
                sizes[-1] += 1
                record.append(line)
        several = [n for n in sizes if n > 1]
        return len(sizes) >= 2 and (partial or sum(several) < RECORD_LINES * len(several) + (not several))


def _marks(pieces: list[Edge], vertical: list[Box], cells: list[tuple[float, float]], words: list[Word]) -> set[int]:
    """The ids of the pieces that draw a mark: a closed box drawn around one value, not a border. Its top and
    its bottom have the same ends, give or take SNAP, with sides drawn at both ends between them; it holds a word (its
    centre inside the box) and is no taller than a line (LINE_PITCH times the largest type size of `words`); it is
    narrower by more than SNAP than the band's cell that holds its middle; and neither its top nor its bottom meets another piece at its level (it stands alone). Only pieces narrower than
    their cell are paired, each with those under it within a line, so the pairing runs in about the time the pieces
    take to sort."""
    def inner(e: Edge) -> bool:
        cell = _holding((e.box.x0 + e.box.x1) / 2, cells)
        if cell is None:
            return False
        a, b = cells[cell]
        return e.box.x1 - e.box.x0 < b - a - SNAP

    def at(level: float, x0: float, x1: float) -> int:
        """How many pieces at `level` meet x0..x1."""
        return sum(abs(_level(c) - level) <= SNAP and c.box.x0 <= x1 + SNAP and c.box.x1 >= x0 - SNAP
                   for k in (-1, 0, 1) for c in levels.get(round(level / SNAP) + k, ()))

    def side(x: float, top: float, bottom: float) -> bool:
        return any(abs(e.centre - x) <= SNAP and e.top <= top + SNAP and e.bottom >= bottom - SNAP
                   for k in (-1, 0, 1) for e in uprights.get(round(x / SNAP) + k, ()))

    candidates = sorted((e for e in pieces if inner(e)), key=_level)
    if len(candidates) < 2:
        return set()
    levels: dict[int, list[Edge]] = {}
    for e in pieces:
        levels.setdefault(round(_level(e) / SNAP), []).append(e)
    uprights: dict[int, list[Box]] = {}
    for e in vertical:
        uprights.setdefault(round(e.centre / SNAP), []).append(e)
    tallest = LINE_PITCH * max((w.size for w in words), default=0.0) / PT_PER_MM
    marks: set[int] = set()
    for i, a in enumerate(candidates):
        for b in candidates[i + 1:]:
            height = _level(b) - _level(a)
            if height > tallest:
                break
            if height <= SNAP or abs(a.box.x0 - b.box.x0) > SNAP or abs(a.box.x1 - b.box.x1) > SNAP:
                continue
            held = [w for w in words if a.box.x0 < w.box.centre < a.box.x1
                    and _level(a) < (w.box.top + w.box.bottom) / 2 < _level(b)]
            if (held and at(_level(a), a.box.x0, a.box.x1) == 1 and at(_level(b), b.box.x0, b.box.x1) == 1
                    and all(side(x, _level(a), _level(b)) for x in (a.box.x0, a.box.x1))):
                marks.update((id(a), id(b)))
    return marks


def _banded_alike(page: Page, band: _Band, line: _Line) -> bool:
    """Whether `line` is drawn in a band of the same cells as `band`."""
    own = _band(page, [line])
    return own is not None and _same_cells(band, own)


def _resumes(page: Page, lines: list[_Line], i: int, band: _Band) -> bool:
    """Whether a grid ended over lines[i] resumes (rule 4): a line from lines[i] on is drawn in a band as wide as the
    header's, `band`, before a line that starts a table outside the grid of the line above it."""
    for j in range(i, len(lines)):
        if _starts(page, lines, j) and not _ruled(page, lines[j - 1], lines[j]):
            return False
        own = _band(page, [lines[j]])
        if own is not None and _same_extent(band, own):
            return True
    return False


def _past(page: Page, lines: list[_Line], i: int, line: _Line, grid: _Grid, band: _Band) -> bool:
    """Whether `line` (lines[i], or it joined to the next) ends a table that rules its records, set more than a line
    pitch under its grid and under the line above it (rule 4): beyond the grid's sides, holding running text (a
    segment wider than NOTE_WIDTH of the grid), or under a frame that does not resume (_resumes); with no frame, a line
    within the sides and running across none of it stays a row."""
    top = min(w.box.top for w in line.words)
    return (top - max(grid.bottom, lines[i - 1].bottom) > LINE_PITCH * line.size
            and (not grid.within(line)
                 or any(seg.box.width > NOTE_WIDTH * (grid.right - grid.left) for seg in line.segments)
                 or (grid.framed and not _resumes(page, lines, i, band))))


def _grid(page: Page, band: _Band, lines: list[_Line], end: int) -> _Grid:
    """The grid of the table whose header band is `band` and whose body starts at lines[end] (rule 4). Its rules are
    the pieces of border longer than SNAP drawn across its body, but for the marks (_marks) and those drawn from a
    word's start within its height (struck out or underlined). Its body ends over the header (rule 2) of the first
    line under it that starts a table (in a frame, one not drawn in a band of the band's cells; one with a piece drawn
    between its header and the line above). Framed, it ends at the last rule drawn over the place where the frame's
    sides, drawn down from the band's bottom, end. With no sides, it ends at the last rule drawn across it, each within
    BAND_REACH under a line set since the one before, all drawn alike (in pieces, one ending at a side between its
    outer sides, or whole, no side drawn down from a whole one's ends), and before a rule with a piece that does not
    end where a piece of the band's top or bottom border ends (another drawing). Its values are the band's cells
    filled to show one."""
    left, right = band.cells[0][0], band.cells[-1][1]
    vertical = [e.box for e in page.edges if e.vertical and not e.white]
    drawn = [e for e in _drawn(page) if e.box.width > SNAP and e.box.x0 < right - SNAP and e.box.x1 > left + SNAP]
    cuts = _ends(x for e in drawn if min(abs(_level(e) - band.top), abs(_level(e) - band.bottom)) <= SNAP
                 for x in (e.box.x0, e.box.x1))
    words = [w for line in lines[end:] for w in line.words]
    starts: dict[int, list[Word]] = {}
    for w in words:
        starts.setdefault(round(w.box.x0 / SNAP), []).append(w)

    def struck(e: Edge) -> bool:
        """Whether `e` is drawn from a word's start within its height: it strikes the word out, or underlines it."""
        return any(abs(e.box.x0 - w.box.x0) <= SNAP and w.box.top < _level(e) < w.box.bottom
                   for k in (-1, 0, 1) for w in starts.get(round(e.box.x0 / SNAP) + k, ()))

    under = [e for e in drawn if _level(e) > band.bottom + SNAP and not struck(e)]
    marks = _marks(under, vertical, band.cells, words)
    under = [e for e in under if id(e) not in marks]
    closed = min(_upright_end(vertical, x, band.bottom) for x in (left, right))
    framed = closed > band.bottom + SNAP

    def opens(i: int) -> float | None:
        """Where the table lines[i] starts lies, the middle of its header's first line (rule 2), when lines[i]
        starts a table under the grid: not drawn in a band of the band's cells in a frame, nor set in a record (no
        piece drawn between its header's top line and the line above)."""
        if not _starts(page, lines, i) or (framed and _banded_alike(page, band, lines[i])):
            return None
        first = _header_block(page, lines, i, end)[0]
        top = min(w.box.top for w in lines[first].words)
        if first > end and not any(lines[first - 1].bottom - SNAP <= _level(e) <= top + SNAP for e in under):
            return None
        return _middle(lines[first])

    start = next((y for i in range(end, len(lines)) if (y := opens(i)) is not None), math.inf)
    bottom = band.bottom
    whole: bool | None = None           # with no sides, whether the body's rules are drawn whole, not in pieces
    for y in _ends(_level(e) for e in under):
        pieces = [(e.box.x0, e.box.x1) for e in under if abs(_level(e) - y) <= SNAP]
        if start < y or (framed and y > closed + SNAP):
            break
        if framed:
            if _across(page, y, left, right):
                bottom = y
        elif not all(any(abs(x - cut) <= SNAP for cut in cuts) for piece in pieces for x in piece):
            break
        elif _across(page, y, left, right):
            drawn_whole = not any(left + SNAP < x < right - SNAP for piece in pieces for x in piece)
            if ((whole is not None and drawn_whole != whole)
                    or (drawn_whole and any(_upright_end(vertical, x, y) > y + SNAP for x in (left, right)))):
                break
            over = [ln.bottom for ln in lines[end:] if bottom < _middle(ln) < y]
            if not over or y - max(over) > BAND_REACH:
                break
            whole, bottom = drawn_whole, y
    reach = max(bottom, max((y for y in _ends(_level(e) for e in under) if y <= closed + SNAP), default=bottom))
    closing = tuple(y for y in _ends(_level(e) for e in under) if y <= reach + SNAP and _across(page, y, left, right))
    values = tuple(f.box for f in page.fills if f.box.top >= band.bottom - SNAP and f.box.bottom <= reach + SNAP
                   and f.box.width > SNAP and f.box.bottom - f.box.top > SNAP
                   and (cell := _holding(f.box.centre, band.cells)) is not None
                   and band.cells[cell][0] - SNAP <= f.box.x0 and f.box.x1 <= band.cells[cell][1] + SNAP)
    return _Grid(left, right, band.bottom, bottom,
                 tuple(sorted((_level(e), e.box.x0, e.box.x1) for e in under if _level(e) <= reach + SNAP)), framed,
                 reach, band.cells, closing, values)


def _spans_body_cells(page: Page, band: _Band, lines: list[_Line]) -> bool:
    """Whether every heading cell spans occupied subdivisions in its own frame."""
    left, right = band.cells[0][0], band.cells[-1][1]
    vertical = [e.box for e in page.edges if e.vertical and not e.white]
    ends = [left] + [b for _, b in band.cells]
    closed = min(_upright_end(vertical, x, band.bottom) for x in ends)
    next_header = next((min(w.box.top for w in line.words) for line in lines if line.header), math.inf)
    closed = min(closed, next_header)
    if closed <= band.bottom + SNAP:
        return False
    body = [line for line in lines if min(w.box.top for w in line.words) >= band.bottom - SNAP
            and line.bottom <= closed + SNAP]
    rows = [line.words for line in body]
    if not rows:
        return False
    drawn = [(_level(e), e.box) for e in _drawn(page)
             if band.bottom + SNAP < _level(e) <= closed + SNAP and left - SNAP <= e.box.x0 < e.box.x1 <= right + SNAP]
    layers = [(y, [(b.x0, b.x1) for z, b in drawn if abs(y - z) <= SNAP]) for y in _ends(y for y, _ in drawn)]

    def subdivided(a: float, b: float, required: int = 1) -> bool:
        confirmed: list[float] = []
        for y, pieces in layers:
            if not any(x <= a + SNAP and y >= b - SNAP for x, y in _joined(pieces)):
                continue
            cuts = _ends(x for piece in pieces for x in piece if a + SNAP < x < b - SNAP)
            for x in cuts:
                if any(abs(x - known) <= SNAP for known in confirmed):
                    continue
                sides = [(top, bottom) for top, bottom in _uprights(vertical, x) if top - SNAP <= y <= bottom + SNAP]
                if any(any(a <= w.box.centre < x - SNAP for w in words)
                       and any(x + SNAP < w.box.centre <= b for w in words)
                       and all(w.box.x1 <= x + SNAP or w.box.x0 >= x - SNAP for w in words)
                       and any(all(top - SNAP <= w.box.top and w.box.bottom <= bottom + SNAP for w in words)
                               for top, bottom in sides) for words in rows):
                    confirmed.append(x)
                    if len(confirmed) == required:
                        return True
        return False

    if all(subdivided(a, b) for a, b in band.cells):
        return True
    if len(band.cells) != 3:
        return False

    # Two drawn label boxes flanking a subdivided grid form panels under the title band.
    def field_box(a: float, b: float) -> bool:
        if (not _across(page, closed, a, b)
                or any(a + SNAP < edge.centre < b - SNAP and edge.top < closed - SNAP
                       and edge.bottom > band.bottom + SNAP for edge in vertical)):
            return False
        pairs = 0
        for line in body:
            segments = [seg for seg in line.segments if a - SNAP <= seg.box.x0 and seg.box.x1 <= b + SNAP]
            if (len(segments) == 2 and segments[0].bold and segments[0].words[-1].text.endswith(":")
                    and all(not word.bold for word in segments[1].words)):
                pairs += 1
                if pairs == 3:
                    return True
        return False

    first, middle, last = band.cells
    return field_box(*first) and field_box(*last) and subdivided(*middle, required=2)


def _append_cells(row: list[str], boxes: list[Box | None],
                  following: list[str], following_boxes: list[Box | None]) -> None:
    for col, box in enumerate(following_boxes):
        if box is None:
            continue
        row[col] = " ".join(filter(None, (row[col], following[col])))
        previous = boxes[col]
        boxes[col] = box if previous is None else previous.union(box)


def _cells(line: _Line, columns: list[_Column], gap: float | None) -> dict[int, Box]:
    """The words' combined boxes in each column (rule 5), if all words fit."""
    cells: dict[int, Box] = {}
    for word, column in _places(line, columns, gap):
        if column is None:
            return {}
        cells[column] = cells[column].union(word.box) if column in cells else word.box
    return cells


def _occupied_cells(line: _Line, columns: list[_Column]) -> dict[int, Box]:
    """The words' combined boxes in each column of a table drawn as cells, if all words fit."""
    return _cells(line, columns, None)


def _aligned_cells(cells: dict[int, Box], reference: dict[int, Box], least: int = 2) -> bool:
    """At least `least` cells, accounting for half the row, share a left or right edge."""
    matches = sum(min(abs(cells[k].x0 - reference[k].x0), abs(cells[k].x1 - reference[k].x1)) <= SNAP
                  for k in cells.keys() & reference.keys())
    return matches >= least and 2 * matches >= len(cells)


def _nearby_row(above: _Line, below: _Line) -> bool:
    return below.bottom - above.bottom <= 2 * max(above.size, below.size)


def _staggered_cells(lines: list[_Line], i: int, columns: list[_Column]
                     ) -> tuple[dict[int, Box], dict[int, Box], float] | None:
    """A few fields at the right of a printed line sit beside a lower baseline."""
    if not 0 <= i < len(lines) - 1:
        return None
    raised, main = lines[i:i + 2]
    shift = main.bottom - raised.bottom
    if raised.bold or main.bold or not 0 < shift <= max(raised.size, main.size):
        return None
    right = _occupied_cells(raised, columns)
    left = _occupied_cells(main, columns)
    if not right or not left or len(right) >= len(left) or min(right) <= max(left):
        return None
    return right, left, shift


def _staggered_row(page: Page, lines: list[_Line], i: int, columns: list[_Column]) -> _Line | None:
    """Join the baselines when a neighbouring unruled row has the same staggered fields."""
    cells = _staggered_cells(lines, i, columns)
    if cells is None:
        return None
    raised, main = lines[i:i + 2]
    right, left, shift = cells
    if len(right) < 2 or any(_borders(page, row.words) != (None, None) for row in (raised, main)):
        return None
    for j in (i - 2, i + 2):
        nearby = _staggered_cells(lines, j, columns)
        if nearby is None:
            continue
        right_next, left_next, offset = nearby
        pitch = abs(lines[j + 1].bottom - main.bottom)
        if (right.keys() != right_next.keys() or left.keys() != left_next.keys()
                or abs(shift - offset) > SNAP or not main.size < pitch <= 2 * main.size + SNAP
                or not _aligned_cells(right, right_next) or not _aligned_cells(left, left_next)):
            continue
        words = sorted(raised.words + main.words, key=lambda word: word.box.x0)
        segments = {id(segment): segment for row in (raised, main) for segment in row.segments}
        return _Line(words, sorted(segments.values(), key=lambda segment: segment.box.x0), raised.beside or main.beside)
    return None


def _nested(a: _Band | None, b: _Band | None) -> bool:
    """Whether the sides of one band are all sides of the other, give or take SNAP (one divides or joins the
    other's cells), or either is no band."""
    if a is None or b is None:
        return True
    x, y = _band_ends(a), _band_ends(b)
    return (all(any(abs(u - v) <= SNAP for v in y) for u in x)
            or all(any(abs(u - v) <= SNAP for v in x) for u in y))


def _same_cells(upper: _Band, lower: _Band) -> bool:
    return len(upper.cells) == len(lower.cells) and all(abs(a - c) <= SNAP and abs(b - d) <= SNAP
                                                       for (a, b), (c, d) in zip(upper.cells, lower.cells))


def _aligned_row_below(page: Page, lines: list[_Line], i: int, cells: dict[int, Box],
                       columns: list[_Column], ruled: bool) -> bool:
    """Whether a nearby ordinary row shares the placement of the leading bold rows."""
    for j in range(i + 1, len(lines)):
        following = lines[j]
        if not _nearby_row(lines[j - 1], following) or _title(page, lines, j):
            return False
        if not _aligned_cells(cells, _occupied_cells(following, columns)):
            return False
        if not following.header:
            return True
        if (ruled and not _ruled(page, lines[j - 1], following)
                or not ruled and _band(page, [following]) is not None):
            return False
    return False


def _bold_data_row(page: Page, lines: list[_Line], end: int, i: int, columns: list[_Column], band: _Band) -> bool:
    """A bold printed line can belong to the main part of a table with drawn headings."""
    line = lines[i]
    cells = _occupied_cells(line, columns)
    if len(cells) < 2:
        return False
    local = _band(page, [line])
    if local is not None:
        return (i == end and abs(local.top - band.bottom) <= SNAP and _same_cells(band, local)
                and _aligned_row_below(page, lines, i, cells, columns, ruled=True))
    if i == end:
        return (line.bottom - band.bottom <= 2 * line.size + SNAP
                and _aligned_row_below(page, lines, i, cells, columns, ruled=False))
    previous = lines[i - 1]
    if not _nearby_row(previous, line):
        return False
    top, bottom = _borders(page, previous.words)
    if top is not None and bottom is not None and _across(page, bottom, band.cells[0][0], band.cells[-1][1]):
        return False
    return (_aligned_cells(cells, _occupied_cells(previous, columns))
            and (_staggered_cells(lines, i + 1, columns) is None
                 or _staggered_row(page, lines, i + 1, columns) is not None))


def _row_label(line: _Line, columns: list[_Column], gap: float
               ) -> tuple[Segment, list[tuple[Word, int | None]]] | None:
    """A bold label left of the heading and plain values at all the headings' right edges."""
    if len(columns) < 3 or len(line.segments) < 2:
        return None
    label = line.segments[0]
    if not label.bold or label.box.x1 >= columns[0].x0 or label.words[-1].text.endswith(":"):
        return None
    label_words = {id(word) for word in label.words}
    placed = _places(line, columns, gap)
    if any((column is None) != (id(word) in label_words) or (column is not None and word.bold)
           for word, column in placed):
        return None
    ends: dict[int, float] = {}
    for word, column in placed:
        if column is not None:
            ends[column] = max(word.box.x1, ends.get(column, word.box.x1))
    if len(ends) != len(columns) or any(abs(ends[k] - c.x1) > SNAP for k, c in enumerate(columns)):
        return None
    return label, placed


def _row_places(page: Page, lines: list[_Line], i: int, line: _Line, columns: list[_Column],
                gap: float | None, header: list[_Line]) -> list[tuple[Word, int | None]]:
    """Put the repeated unheaded row labels into the first column of a text table."""
    normal = _outer_places(page, line, columns, gap, header)
    if gap is None or not any(column is None for _, column in normal):
        return normal
    labelled = _row_label(line, columns, gap)
    if labelled is None:
        return normal
    label, placed = labelled
    for j in (i - 1, i + 1):
        if not 0 <= j < len(lines):
            continue
        other = _row_label(lines[j], columns, gap)
        if (other is not None and abs(lines[j].bottom - line.bottom) <= 2 * max(lines[j].size, line.size)
                and abs(label.box.x0 - other[0].box.x0) <= SNAP):
            return [(word, 0 if column is None else column) for word, column in placed]
    return normal


def _option_list(line: _Line) -> bool:
    """A bold label ending in a colon followed by plain choices set along the one line."""
    if len(line.segments) < 2:
        return False
    for k, word in enumerate(line.words):
        if word.text.endswith(":"):
            label = line.words[:k] if word.text == ":" else line.words[:k + 1]
            values = line.words[k + 1:]
            return bool(label and values and all(w.bold for w in label) and all(not w.bold for w in values))
    return False


def _options_before_table(page: Page, lines: list[_Line], end: int, i: int) -> bool:
    return (end < i < len(lines) and _starts(page, lines, i)
            and all(_option_list(line) for line in lines[end:i]) and _band(page, [lines[i]]) is not None)


def _repeated_heading(page: Page, band: _Band, line: _Line, columns: list[_Column]) -> bool:
    """A new drawn band which restates all but at most one of the headings."""
    heading = _drawn_columns(page, [line])
    if heading is None or not _same_cells(band, heading.band) or len(heading.columns) != len(columns):
        return False
    matching = sum(current.name == following.name for current, following in zip(columns, heading.columns))
    return matching >= max(len(columns) - 1, 3)


def _companion_column(lead: _Line, companion: _Line, columns: list[_Column]) -> int | None:
    """The single column carrying a distinct line alongside a multi-cell list row."""
    if len(lead.segments) < 3 or len(companion.segments) != 1:
        return None
    top = min(w.box.top for w in companion.words)
    if top < lead.bottom - SNAP or companion.bottom - lead.bottom > LINE_PITCH * lead.size:
        return None
    occupied = {k for _, k in _places(lead, columns, None)}
    segment = companion.segments[0]
    column = _holding(segment.box.centre, [(c.x0, c.x1) for c in columns])
    if (None in occupied or len(occupied) < 3 or column is None or column == 0
            or not columns[column].x0 <= segment.box.x0 <= segment.box.x1 <= columns[column].x1):
        return None
    if not any(columns[column].x0 <= s.box.x0 and s.box.x1 <= columns[column].x1
               and abs(s.box.x0 - segment.box.x0) <= SNAP for s in lead.segments):
        return None
    return column


def _companions(page: Page, lines: list[_Line], start: int, band: _Band,
                columns: list[_Column]) -> int | None:
    """An unruled list begins with two repeated bold leader-and-companion rows."""
    leading = lines[start:start + 4]
    if len(leading) != 4 or not all(line.bold for line in leading):
        return None
    first, extra, second, extra2 = leading
    if not 0 <= min(w.box.top for w in first.words) - band.bottom <= LINE_PITCH * first.size:
        return None
    column = _companion_column(first, extra, columns)
    if column is None or _companion_column(second, extra2, columns) != column:
        return None
    if first.segments[0].box.x0 >= extra.segments[0].box.x0 or second.segments[0].box.x0 >= extra2.segments[0].box.x0:
        return None
    if extra2.bottom - second.bottom > extra.bottom - first.bottom + SNAP:
        return None
    if any(_band(page, [line]) is not None for line in leading):
        return None
    return column


def _companion_line(lines: list[_Line], i: int, columns: list[_Column], column: int) -> bool:
    return any(_companion_column(lines[k], lines[k + 1], columns) == column
               for k in (i - 1, i) if 0 <= k < len(lines) - 1)


def _companion_group(lines: list[_Line], i: int, columns: list[_Column], column: int) -> bool:
    line = lines[i]
    if (not line.bold or len(line.segments) != 1 or line.words[-1].text.endswith(":")
            or i + 4 >= len(lines)):
        return False
    segment = line.segments[0]
    if not columns[column].x0 <= segment.box.x0 <= segment.box.x1 <= columns[column].x1:
        return False
    lead = lines[i + 1]
    if not 0 <= min(w.box.top for w in lead.words) - line.bottom <= LINE_PITCH * line.size:
        return False
    return all(_companion_column(lines[k], lines[k + 1], columns) == column for k in (i + 1, i + 3))


def _table(page: Page, lines: list[_Line], start: int,
           floor: int, detail: bool = False) -> tuple[BodyTable | None, int]:
    """The table whose header row is lines[start], and the index of the
    first line after it; lines before `floor` belong to an earlier table.
    The table is None for a header under which no row is read and no line
    left out, when it is read from its words and framed alone in one box, or
    when it reads as a title or a label (rule 4). With `detail`, the table
    carries its reading (reading.TableReading: `_reading_of`), kept of what
    the reading holds already: each row's lines, each line's words per
    column, the lines left out."""
    stub = _stub_header(page, lines, start)
    close = math.inf
    if stub is None:
        first, i, columns, gap = _header(page, lines, start, floor)
        band = _band(page, lines[first:i]) if gap is None else None
    else:
        i, drawn, band, close = stub
        first, columns, gap = start, _reaching(page, drawn.columns), None
    end = i
    group_strip = _grouped_header(page, lines, start) if first == start and end == start + 1 else None
    values_at = -1
    grid = _grid(page, band, lines, end) if band is not None else None
    # A header in a band of one cell has no columns drawn, but its frame may enclose lines (rule 4).
    outline = band or _band(page, lines[first:end], minimum_cells=1)
    if columns and outline is not None and gap is not None:
        columns[0].frame = (outline.cells[0][0], outline.cells[-1][1])
    frame = grid or (_grid(page, outline, lines, end) if outline is not None else None)
    # Whether the grid rules its records is read from the lines in its frame, its body and any table under it.
    in_frame = [line for line in lines[end:] if grid is not None and grid.framed_in(line)]
    ruled = grid is not None and grid.rules_records(page, in_frame)
    companion = _companions(page, lines, end, band, columns) if band is not None else None
    previous: _Line | None = None
    record: list[_Line] = []                    # the lines making up the last row read
    # The lines rule 2 took in under the header that its band's bottom left out of it: rows, not the header's.
    _, taken = _header_block(page, lines, end - 1, end - 1)
    rows: list[list[str]] = []
    boxes: list[list[Box | None]] = []
    groups: list[int] = []
    unplaced = 0
    records: list[list[tuple[tuple[Word, ...], ...]]] = []     # with `detail`: per row, its lines' words per column
    left_out: list[tuple[Word, ...]] = []                       # with `detail`: the words of each line left out
    while i < len(lines):
        line = lines[i]
        if min(w.box.top for w in line.words) >= close - SNAP:
            break
        if not line.header and _stub_header(page, lines, i) is not None:
            break
        joined = _staggered_row(page, lines, i, columns) if band is not None else None
        if joined is not None:
            line = joined
        inside = ruled and grid.inside(line)
        if ruled and rows and _past(page, lines, i, line, grid, band):
            break
        if _title(page, lines, i):
            break
        enclosed = frame is not None and frame.encloses(line)
        if line.paired_fields and not enclosed:
            previous = None
            i += 1
            continue
        note = line.note
        if not inside and (note or (gap is None and _running(line, columns))):
            check_frame = gap is None and (note or isinstance(page, _Side))
            if not check_frame or not enclosed:
                break
        group = joined is None and not note and _group(page, lines, i, columns, gap, end)
        companion_line = companion is not None and line.bold and _companion_line(lines, i, columns, companion)
        if joined is None and not note and not group and not companion_line and companion is not None:
            group = _companion_group(lines, i, columns, companion)
        group_values = i == values_at
        if joined is None and group_strip is not None and i + 1 < len(lines):
            strip = _group_band(page, line, lines[i + 1], lines[start])
            if strip is not None and _same_extent(group_strip, strip):
                group = True
                values_at = i + 1
        if line.header and not (group or group_values):
            if rows and band is not None and _repeated_heading(page, band, line, columns):
                break
            drawn_row = _ruled(page, lines[i - 1], line) and (
                (ruled and grid.framed_in(line)) or _nested(_band(page, [line]), _band(page, [lines[i - 1]]) or band))
            if not inside and not companion_line and (gap is not None or not rows or not drawn_row):
                if ((band is None or not _bold_data_row(page, lines, end, i, columns, band))
                        and not (rows and _bold_row(lines, end, i, columns, gap))):
                    break
        if (not (group or group_values or companion_line or inside) and line.bold and len(line.segments) == 1
                and i >= taken):
            first_panel_row = (isinstance(page, _Panel) and i == end and not line.words[-1].text.endswith(":")
                               and min(w.box.top for w in line.words) <= page.heading_bottom + BAND_REACH
                               and all(col is not None for _, col in _places(line, columns, gap)))
            inside_cell = gap is None and _bold_cell(page, lines, i, end, grid, columns)
            if not (first_panel_row or inside_cell or _continued(page, lines, i, end)):
                break
        i += 2 if joined is not None else 1
        cells: list[list[Word]] = [[] for _ in columns]
        placed = True
        if group:
            groups.append(len(rows))
            cells[0] = list(line.words)
        else:
            for w, col in _row_places(page, lines, i - 1, line, columns, gap, lines[first:end]):
                if col is None:
                    placed = False
                else:
                    cells[col].append(w)
        if not placed:
            previous = None
            unplaced += 1
            if detail:
                left_out.append(tuple(line.words))
            continue
        row, row_boxes = [], []
        for words in cells:
            words.sort(key=lambda w: w.box.x0)
            row.append(" ".join(w.text for w in words))
            box = None
            for w in words:
                box = w.box if box is None else box.union(w.box)
            row_boxes.append(box)
        same_record = (ruled and previous is not None and not group and grid.framed_in(line)
                       and grid.parted(record, line) is None)
        wrap = (gap is None and previous is not None and not group and i >= end + 3 and previous is lines[i - 2]
                and _centred_continuation(page, lines[i - 3], previous, line, columns))
        if same_record or wrap:
            _append_cells(rows[-1], boxes[-1], row, row_boxes)
            record.append(line)
            if detail:
                records[-1].append(tuple(map(tuple, cells)))
        else:
            rows.append(row)
            boxes.append(row_boxes)
            record = [line]
            if detail:
                records.append([tuple(map(tuple, cells))])
        previous = None if group else line
    if rows and band is not None and len(columns) == len(band.cells) and _spans_body_cells(page, band, lines[end:i]):
        return None, i
    if not rows and unplaced and gap is not None and _options_before_table(page, lines, end, i):
        return None, i
    if not rows and not unplaced and ((gap is not None and _boxed(page, lines[first:end]))
                                      or _titled(lines, first, end, columns, gap)):
        return None, i
    return BodyTable(page.number, [c.name for c in columns], rows, boxes, unplaced, tuple(groups)).read_from(
        _reading_of(page, columns, gap, ruled, records, groups, left_out) if detail else None), i


def _same_words(a: list[Word], b: list[Word]) -> bool:
    return len(a) == len(b) and all(x is y for x, y in zip(a, b))


def _header_cells(columns: list[_Column]) -> list[HeaderCell]:
    """A header's cells as the engines' contract gives them (reading.HeaderCell), from what its columns hold: over
    each column, a cell of its own words, tier 1 under a label and 0 otherwise; a label's words, one cell
    over the columns side by side it names, tier 0; a column read from drawn cells, a cell of its name, its box that
    of the words that name it (`named_by`)."""
    cells = []
    for k, column in enumerate(columns):
        own = column.words[column.label:]
        if not column.words:
            cells.append(HeaderCell(column.name, Segment(tuple(column.named_by)).box if column.named_by else None,
                                    k, k, 0))
        elif own:
            words = Segment(tuple(own))
            cells.append(HeaderCell(words.text, words.box, k, k, 1 if column.label else 0))
    k = 0
    while k < len(columns):
        label = columns[k].words[:columns[k].label]
        last = k
        while label and last + 1 < len(columns) and _same_words(columns[last + 1].words[:columns[last + 1].label],
                                                                 label):
            last += 1
        if label:
            words = Segment(tuple(label))
            cells.append(HeaderCell(words.text, words.box, k, last, 0))
        k = last + 1
    return cells


def _reading_of(page: Page, columns: list[_Column], gap: float | None, ruled: bool,
                records: list[list[tuple[tuple[Word, ...], ...]]], groups: list[int],
                left_out: list[tuple[Word, ...]]) -> TableReading:
    """The table `_table` read, as the engines' contract gives it (reading.py): its columns' extents, its header's
    cells (`_header_cells`), each row the lines it took, the lines it left out, and its evidence: its header read
    from its words or from drawn cells, a grid ruling its records, a side or a panel of the page."""
    evidence = Evidence.HEADER_BAND if gap is None else Evidence.HEADER_WORDS
    if ruled:
        evidence |= Evidence.RULED
    if isinstance(page, _Panel):
        evidence |= Evidence.PANEL
    elif isinstance(page, _Side):
        evidence |= Evidence.SIDE
    flagged = set(groups)
    return reading_table(page.number, [(c.x0, c.x1) for c in columns], _header_cells(columns),
                         [RowRead(tuple(parts), r in flagged) for r, parts in enumerate(records)], left_out,
                         Source(Engine.READER, evidence))


def _gaps(page: Page, band: _Band) -> list[tuple[float, float]]:
    """The band's gaps, left to right (rule 8): the intervals between its outer sides, wider than SNAP, over which
    neither its top border nor its bottom border is drawn, and in which nothing else drawn shows between them (a
    border, a side, a picture or a dark fill)."""
    drawn = sorted((e.box.x0, e.box.x1) for e in _drawn(page)
                   if min(abs(_level(e) - band.top), abs(_level(e) - band.bottom)) <= SNAP)
    shown = [e.box for e in page.edges if not e.white] + [image.box for image in page.images]
    shown += [fill.box for fill in page.fills if fill.dark]
    gaps, x = [], band.cells[0][0]
    for a, b in drawn:
        inset = min(SNAP, (a - x) / 4)
        if a - x > SNAP and not any(box.x1 > x + inset and box.x0 < a - inset and box.top < band.bottom
                                    and box.bottom > band.top for box in shown):
            gaps.append((x, a))
        x = max(x, b)
    return gaps


def _strips(gaps: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Where the gaps cut the page (rule 8), left to right: each strip from one gap's middle to the next one's, the
    outer strips without end."""
    cuts = [-math.inf] + [(a + b) / 2 for a, b in gaps] + [math.inf]
    return list(zip(cuts, cuts[1:]))


def _gapped(page: Page, lines: list[_Line], start: int, floor: int) -> tuple[int, int, _Band, list] | None:
    """The header around the header row lines[start] (rules 2, 3) when it heads tables set side by side (rule 8):
    the index of its first line and of the first line under it, the band, and its gaps; None otherwise. The band is
    that of the header's lines from one of them down, the first such band with gaps that names two columns or more on
    each side of them (two of its cells there hold words of the header)."""
    first, end, _, _ = _header(page, lines, start, floor)
    header = [w for line in lines[first:end] for w in line.words]
    for k in range(first, end):
        band = _band(page, lines[k:end])
        gaps = _gaps(page, band) if band is not None else []
        if gaps and all(len({j for w in header for j, (a, b) in enumerate(band.cells)
                             if lo < w.box.centre <= hi and a <= w.box.centre <= b}) >= 2
                        for lo, hi in _strips(gaps)):
            return first, end, band, gaps
    return None


def _crosses(page: Page, line: _Line, gaps: list[tuple[float, float]], below: float) -> bool:
    """Whether `line` crosses one of the gaps of tables set side by side (rule 8): a segment of it runs over a whole
    gap, or it lies under a border drawn across one (its pieces joined, `_across`), lower than `below`."""
    if any(s.box.x0 < a and s.box.x1 > b for s in line.segments for a, b in gaps):
        return True
    top = min(w.box.top for w in line.words)
    return any(below < _level(e) <= top + SNAP and _across(page, _level(e), a, b)
               for e in _drawn(page) for a, b in gaps if e.box.x0 < b and e.box.x1 > a)


def _spans(line: _Line, gaps: list[tuple[float, float]]) -> bool:
    """Whether `line` has words on two sides of the gaps or more (rule 8)."""
    return len({k for w in line.words for k, (lo, hi) in enumerate(_strips(gaps)) if lo < w.box.centre <= hi}) >= 2


def _follows(page: Page, lines: list[_Line], k: int, gaps: list[tuple[float, float]]) -> bool:
    """Whether the header row lines[k], under tables set side by side, starts what follows them (rule 8): it heads
    other tables set side by side, or it has words on two sides of the gaps or more, unless the line under it is a
    header row that heads other tables set side by side (a title over each)."""
    if _gapped(page, lines, k, k) is not None:
        return True
    return _spans(lines[k], gaps) and not (k + 1 < len(lines) and _starts(page, lines, k + 1)
                                           and _gapped(page, lines, k + 1, k + 1) is not None)


@dataclass
class _Side(Page):
    """A side of tables set side by side (rule 8): the page with only what lies between `lo` and `hi`, the middles of
    the gaps on its left and on its right (without end at the page's sides): the words and the drawing whose centre
    lies there, and the segments cut there."""
    lo: float = -math.inf
    hi: float = math.inf


def _side_header(page: _Side, lines: list[_Line], header_words: set[int]) -> bool:
    """Whether the clipped header starts a table, separating tightly set words by their drawn cells if needed."""
    if all(id(w) in header_words for line in lines for w in line.words):
        return True  # No rows to lose, so leave standalone labels as they are.
    candidates = [i for i, line in enumerate(lines) if any(id(w) in header_words for w in line.words)]
    if any(_starts(page, lines, i) for i in candidates):
        return True
    for i in candidates:
        line = lines[i]
        band = _band(page, [line]) if line.bold else None
        if band is None:
            continue
        cells: dict[int, list[Word]] = {}
        for word in line.words:
            cells.setdefault(_cell_of(word, band.cells), []).append(word)
        segments = line.segments
        line.segments = [Segment(tuple(words)) for words in cells.values()]
        if _starts(page, lines, i):
            return True
        line.segments = segments
    return False


def _parts(page: Page, lines: list[_Line], start: int,
           floor: int) -> tuple[list[tuple[_Side, list[_Line]]], int] | None:
    """Tables set side by side whose header includes lines[start] (rule 8), read apart: per side, left to right, a
    view of the page along with its lines; and the index of the first line under them. None when the header heads no tables
    set side by side."""
    found = _gapped(page, lines, start, floor)
    if found is None:
        return None
    first, end, band, gaps = found
    stop = next((k for k in range(first, len(lines)) if _crosses(page, lines[k], gaps, band.top + SNAP)
                 or (k >= end and _starts(page, lines, k) and _follows(page, lines, k, gaps))), len(lines))
    if stop < end:
        return None
    sides = _strips(gaps)
    if isinstance(page, _Side):
        sides = [(max(lo, page.lo), min(hi, page.hi)) for lo, hi in sides]
    header_words = {id(w) for line in lines[first:end] for w in line.words}
    side_of = {id(w): next(k for k, (lo, hi) in enumerate(sides) if lo < w.box.centre <= hi)
               for line in lines[first:stop] for w in line.words}
    # The words of a printed line that holds words of two sides or more.
    beside = frozenset(id(w) for line in lines[first:stop] if len({side_of[id(v)] for v in line.words}) > 1
                       for w in line.words)
    parts = []
    for k, (lo, hi) in enumerate(sides):
        view = _Side(**{f.name: getattr(page, f.name) for f in fields(Page)}, lo=lo, hi=hi)
        view.words = [w for w in page.words if lo < w.box.centre <= hi]
        view.segments = [Segment(cut) for s in page.segments
                         if (cut := tuple(w for w in s.words if lo < w.box.centre <= hi))]
        view.edges = [e for e in page.edges if lo < e.box.centre <= hi]
        part = _lines(view, [w for line in lines[first:stop] for w in line.words if side_of[id(w)] == k], beside)
        if not _side_header(view, part, header_words):
            return None
        parts.append((view, part))
    return parts, stop


@dataclass
class _Panel(_Side):
    heading_bottom: float = 0


def _drawn_panels(page: Page, lines: list[_Line], start: int) -> tuple[list[tuple[_Panel, list[_Line]]], int] | None:
    """Touching panels with separate titles, graphics and word-aligned headings under one outer frame."""
    if len(page.images) < 2 or isinstance(page, _Panel):
        return None
    drawing = _drawn(page)
    for head in range(start + 1, len(lines)):
        header = lines[head]
        if not header.header or header.bottom - lines[start].bottom > 2 * BAND_REACH:
            break
        band = _band(page, [header])
        if band is None:
            continue
        xs = _band_ends(band)
        frame_edges = [e for e in drawing if e.box.x0 < xs[-1] and e.box.x1 > xs[0]
                       and min(abs(_level(e) - band.top), abs(_level(e) - band.bottom)) <= SNAP]
        if any(not any(x - SNAP <= e.box.x0 <= e.box.x1 <= x + SNAP for x in xs) for e in frame_edges):
            continue
        titles = lines[start:head]
        _, title_bottom = _borders(page, [w for title in titles for w in title.words])
        if title_bottom is None or abs(title_bottom - band.top) > SNAP:
            continue

        def inside(box: Box, left: float, right: float) -> bool:
            return left - SNAP <= box.x0 and box.x1 <= right + SNAP

        images = []
        for left, right in band.cells:
            headings = [s.box for s in header.segments if inside(s.box, left, right)]
            if len(headings) < 2 or any(sum(inside(s.box, left, right) for s in title.segments) != 1
                                       or len(title.segments) != len(band.cells) for title in titles):
                break
            beside = [image.box for image in page.images if inside(image.box, left, right)
                      and image.box.x1 <= min(b.x0 for b in headings)
                      and min(w.box.top for w in titles[0].words) - SNAP <= image.box.top <= band.top + SNAP
                      and image.box.bottom >= band.bottom + band.bottom - band.top]
            if len(beside) != 1:
                break
            images.extend(beside)
        if len(images) != len(band.cells):
            continue
        last_image = max(box.bottom for box in images)
        bottom = min((y for y in {_level(e) for e in drawing}
                      if last_image - SNAP <= y <= last_image + BAND_REACH and _across(page, y, xs[0], xs[-1])),
                     default=None)
        if bottom is None or any(not any(a - SNAP <= band.top and b + SNAP >= bottom for a, b in _joined(
                (e.box.top, e.box.bottom) for e in page.edges if e.vertical and not e.white and abs(e.box.centre - x) <= SNAP))
                                 for x in xs):
            continue
        stop = next((k for k in range(head, len(lines)) if min(w.box.top for w in lines[k].words) >= bottom - SNAP),
                    len(lines))
        if (any(not any(inside(s.box, a, b) for a, b in band.cells) for line in lines[head:stop] for s in line.segments)
                or any(w.box.bottom > bottom + SNAP for line in lines[head:stop] for w in line.words)):
            continue
        parts = []
        for lo, hi in band.cells:
            view = _Panel(**{f.name: getattr(page, f.name) for f in fields(Page)}, lo=lo, hi=hi, heading_bottom=band.bottom)
            view.words = [w for w in page.words if lo < w.box.centre <= hi]
            view.segments = [Segment(cut) for s in page.segments if (cut := tuple(w for w in s.words if lo < w.box.centre <= hi))]
            view.edges = [e for e in page.edges if inside(e.box, lo, hi)]
            part = _lines(view, [w for line in lines[head:stop] for w in line.words if lo < w.box.centre <= hi])
            if not part or not _starts(view, part, 0):
                break
            table, _ = _table(view, part, 0, 0)
            parts.append((view, part, table is not None and bool(table.rows or table.unplaced)))
        if len(parts) == len(band.cells):
            return [(view, part) for view, part, active in parts if active], stop
    return None


def _walk(page: Page, lines: list[_Line], visit) -> list:
    """What `visit(page, lines, start, floor) -> (item, the index of the first line after it)` gives for each header
    row that starts a table (`_starts`), as (the top edge and the foot of the header's first line, item), in reading order:
    top to bottom, while for tables set side by side (rule 8) each side is read as a body of its own, their items in
    the order `_abreast` gives."""
    out: list[tuple[float, float, object]] = []
    i = floor = 0
    while i < len(lines):
        if not _starts(page, lines, i):
            i += 1
            continue
        split = _drawn_panels(page, lines, i) or _parts(page, lines, i, floor)
        if split is not None:
            parts, i = split
            floor = i
            out += _abreast([_walk(side, part, visit) for side, part in parts])
            continue
        first = lines[_header_block(page, lines, i, floor)[0]]
        item, i = visit(page, lines, i, floor)
        floor = i
        out.append((min(w.box.top for w in first.words), first.bottom, item))
    return out


def _abreast(sides: list[list]) -> list:
    """The items read on the sides of tables set side by side (`_walk`), in reading order, band by band and left to
    right: of the next item of each side, the one whose header starts highest, unless the next item of a side further
    left starts on that header's first line (its top above that line's foot)."""
    out = []
    heads = [0] * len(sides)
    while True:
        ready = [k for k, side in enumerate(sides) if heads[k] < len(side)]
        if not ready:
            return out
        high = min(ready, key=lambda k: sides[k][heads[k]][0])
        pick = next(k for k in ready if sides[k][heads[k]][0] < sides[high][heads[high]][1])
        out.append(sides[pick][heads[pick]])
        heads[pick] += 1


def _reading(page: Page, lines: list[_Line], start: int, floor: int) -> tuple[BodyTable | None, int]:
    """`_table` with the table's reading: what `_walk` visits on the contract's path."""
    return _table(page, lines, start, floor, detail=True)


def reader_engine(page: Page, lines: list[_Line]) -> list[TableReading]:
    """The reader as an engine of the contract (reading.TableEngine): the tables `_walk` reads on a page's body
    lines, each as its reading."""
    return [table.reading for _, _, table in _walk(page, lines, _reading) if table is not None]


def read_body_tables(doc: PdfDocument, layout: PageLayout | None = None, *,
                     layers: Layer | None = None) -> list[BodyTable]:
    """Every body table of every page read, in page order; `layout` is the
    page layout, which places the separator lines. `layers`: the
    reader's layers (reading.Layer), LAYERS when None. With none on, the
    reader reads as it always has; with any, each page is read through the
    engines' contract (reader_engine, then reading.as_body_table), and with
    SEAM alone the tables are the same. With WITNESS on and REGIONS off, the
    page is read a second time with the region pass on top of the engines on
    (its records passed as the first reading's), and the tables of the first
    reading the second reads otherwise are marked (witness.mark); with
    REGIONS on, nothing is marked. With BODY on, a page whose header's or
    footer's separator line is not found is read between the places the
    layout states (_placed_words), and every table read there carries
    Mark.BODY."""
    on = LAYERS if layers is None else layers
    if not on:
        out: list[BodyTable] = []
        for page in doc.pages:
            lines = _body_lines(page, layout)
            if lines:
                out += [table for _, _, table in _walk(page, lines, _table) if table is not None]
        return out
    out = []
    for page in doc.pages:
        lines = _body_lines(page, layout)
        placed = False
        if lines is None and on & Layer.BODY:
            words = _placed_words(page, layout)
            if words is not None:
                lines, placed = _lines(page, words), True
        if lines:
            readings = reader_engine(page, lines)
            if on & Layer.LATTICE:
                readings = lattice.replace(page, lines, readings)
            if on & Layer.COLUMNS:
                readings = columns.replace(page, lines, readings)
            engines = [engine for layer, engine in (
                (Layer.LATTICE, lattice.replace), (Layer.COLUMNS, columns.replace)) if on & layer]
            if on & Layer.REGIONS:
                from . import regions       # here, not at the top: the region pass reads with this module's reader
                readings = regions.read(page, lines, readings, engines)
            first = readings
            if on & Layer.RECORDS:
                readings = records.regroup(page, readings)
            if on & Layer.WITNESS and not on & Layer.REGIONS:
                from . import regions
                second = regions.read(page, lines, first, engines)
                if on & Layer.RECORDS:
                    second = records.regroup(page, second)
                readings = witness.mark(readings, second)
            if placed:
                readings = [replace(reading, marks=reading.marks | {Mark.BODY}) for reading in readings]
            out += [as_body_table(reading) for reading in readings]
    return out
