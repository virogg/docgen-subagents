# json-simple code guide

### Values and output

The `org.json.simple` package holds JSON values and writes them.
[JSONObject](src/main/java/org/json/simple/JSONObject.java) is a map,
and [JSONArray](src/main/java/org/json/simple/JSONArray.java) is a list.
[JSONValue](src/main/java/org/json/simple/JSONValue.java) writes either shape;
[JSONAware](src/main/java/org/json/simple/JSONAware.java) and
[JSONStreamAware](src/main/java/org/json/simple/JSONStreamAware.java) let custom values write JSON.
[ItemList](src/main/java/org/json/simple/ItemList.java) splits and joins text items; the example builds an object with an array and prints it.

```java
JSONObject order = new JSONObject();
JSONArray items = new JSONArray();
items.add("tea");
items.add("bread");
order.put("items", items);
order.put("paid", Boolean.TRUE);
// Serialize the complete object.
String json = JSONValue.toJSONString(order);
System.out.println(json);
```

### Parsing JSON

The `org.json.simple.parser` package reads JSON text.
[JSONParser](src/main/java/org/json/simple/parser/JSONParser.java) builds values
from tokens produced by the generated
[Yylex](src/main/java/org/json/simple/parser/Yylex.java) scanner.
[Yytoken](src/main/java/org/json/simple/parser/Yytoken.java) carries token types and values,
while [ParseException](src/main/java/org/json/simple/parser/ParseException.java) reports bad input.
The example reads an object and retrieves its array.

```java
JSONParser parser = new JSONParser();
String input = "{\"items\":[\"tea\",\"bread\"]}";
// Parse failures reach the caller.
JSONObject order = (JSONObject) parser.parse(input);
JSONArray items = (JSONArray) order.get("items");
String first = (String) items.get(0);
System.out.println(first);
```

### Parsing extensions

[ContainerFactory](src/main/java/org/json/simple/parser/ContainerFactory.java)
lets [JSONParser](src/main/java/org/json/simple/parser/JSONParser.java)
create caller chosen map and list containers.
[ContentHandler](src/main/java/org/json/simple/parser/ContentHandler.java)
receives parsing events and can pause processing.
The example supplies linked containers so object entries keep insertion order.

```java
ContainerFactory factory = new ContainerFactory() {
    public java.util.Map createObjectContainer() {
        return new java.util.LinkedHashMap();
    }
    public java.util.List creatArrayContainer() {
        return new java.util.ArrayList();
    }
};
JSONParser parser = new JSONParser();
java.util.Map order = (java.util.Map) parser.parse("{\"id\":7}", factory);
System.out.println(order.get("id"));
```

### Escaping text

[JSONValue.escape](src/main/java/org/json/simple/JSONValue.java#L261)
prepares text
for JSON strings.
It escapes
quotes,
slashes,
and control characters.
The example
shows the escaped
text before writing JSON.

```java
String path = "a/b";
String escaped = JSONValue.escape(path);
// Forward slashes use the library's escape form.
System.out.println(escaped);
String label = "line\nnext";
System.out.println(JSONValue.escape(label));
```

### Typed error getters

[ParseException](src/main/java/org/json/simple/parser/ParseException.java#L39)
exposes an integer
error type
and position.
Its unexpected object
has Object type.
The example
reads the typed fields
and checks
one error kind.

```java
ParseException error = new ParseException(
    4, ParseException.ERROR_UNEXPECTED_CHAR, Character.valueOf('!'));
int position = error.getPosition();
int type = error.getErrorType();
// Inspect the cause at its source position.
if (type == ParseException.ERROR_UNEXPECTED_CHAR) {
    System.out.println(position + ": " + error.getUnexpectedObject());
}
```

### Writing to a writer

[JSONObject.writeJSONString](src/main/java/org/json/simple/JSONObject.java#L48)
writes a map
as JSON text.
It sends output
to a Writer.
The example
uses a StringWriter
to collect
one object
for display.

```java
JSONObject report = new JSONObject();
report.put("count", Long.valueOf(2));
java.io.StringWriter out = new java.io.StringWriter();
// Write the object into the chosen destination.
report.writeJSONString(out);
String json = out.toString();
System.out.println(json);
```

### Handling parse errors

[JSONValue.parseWithException](src/main/java/org/json/simple/JSONValue.java#L104)
reports bad input
with ParseException.
The error
holds a position
and a message.
The example
catches the error
and prints
both details.

```java
String input = "{]";
try {
    JSONValue.parseWithException(input);
} catch (ParseException error) {
    // Show where parsing failed.
    System.out.println(error.getPosition());
    System.out.println(error.getMessage());
}
```

### Joining items with separators

[ItemList.setSP](src/main/java/org/json/simple/ItemList.java#L76)
sets the separator
used by toString.
Items are trimmed
when added.
The example
joins three names
with a pipe
for a compact
text field.

```java
ItemList names = new ItemList();
names.add(" Ada ");
names.add(" Lin ");
names.add(" Jo ");
// Pick a separator for the joined text.
names.setSP("|");
String joined = names.toString();
System.out.println(joined);
```

### Encoding special values

[JSONValue.writeJSONString](src/main/java/org/json/simple/JSONValue.java#L123)
encodes many Java values.
It writes
nonfinite floats
as JSON null.
The example
puts such a value
beside a normal
number in
an array.

```java
JSONArray readings = new JSONArray();
readings.add(Double.valueOf(Double.NaN));
readings.add(Long.valueOf(7));
// The nonfinite reading becomes JSON null.
String json = JSONValue.toJSONString(readings);
System.out.println(json);
```
