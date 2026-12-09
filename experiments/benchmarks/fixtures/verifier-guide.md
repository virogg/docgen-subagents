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

### Escaping text

[JSONValue.escape](src/main/java/org/json/simple/JSONValue.java#L261)
prepares text
for JSON strings.
It leaves
forward slashes
unchanged
in the final text.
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

### Joining items with separators

[ItemList.setSP](src/main/java/org/json/simple/ItemList.java#L76)
sets the separator
used by toString.
Items retain surrounding spaces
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
as quoted JSON strings.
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
