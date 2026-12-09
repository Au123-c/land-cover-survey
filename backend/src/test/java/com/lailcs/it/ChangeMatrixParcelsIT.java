package com.lailcs.it;

import com.fasterxml.jackson.databind.JsonNode;
import org.junit.jupiter.api.Test;

import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ChangeMatrixParcelsIT extends IntegrationTestBase {
    @Test
    void matrixDirectionsIncludeStableAndSmallParcelsWithAccuratePagination() {
        String token = login(SURVEYOR, PWD);
        String task = createTask(token, "双期变化矩阵地块");
        UUID baseline = image(task, "baseline.tif");
        UUID comparison = image(task, "comparison.tif");
        forceStatus(task, "reviewing");

        addParcel(token, task, baseline, 0, 2, 120.1, 0.001);
        addParcel(token, task, comparison, 1, 2, 120.1, 0.001);
        addParcel(token, task, baseline, 2, 2, 120.2, 0.001);
        addParcel(token, task, comparison, 3, 4, 120.2, 0.001);
        addParcel(token, task, baseline, 4, 2, 120.3, 0.00001);
        addParcel(token, task, comparison, 5, 4, 120.3, 0.00001);
        addParcel(token, task, baseline, 6, 6, 120.4, 0.001);
        addParcel(token, task, comparison, 7, 2, 120.4, 0.001);

        String periods = "baseline_task_id=" + task + "&comparison_task_id=" + task
                + "&baseline_image_id=" + baseline + "&comparison_image_id=" + comparison
                + "&baseline_version=8&comparison_version=8";
        String matrix = "/api/v1/land-changes/matrix-parcels?" + periods
                + "&baseline_scope_revision=0&comparison_scope_revision=0&selection=";
        JsonNode overview = read("/api/v1/land-changes?" + periods + "&min_area_m2=50", token);
        assertEquals(2, overview.path("patch_count").asInt());
        assertEquals(1, read(matrix + "pair&from_class=2&to_class=2", token).path("total").asInt());

        JsonNode first = read(matrix + "pair&from_class=2&to_class=4&page_size=1", token);
        JsonNode second = read(matrix + "pair&from_class=2&to_class=4&page_size=1&page=2", token);
        JsonNode large = first.at("/items/0");
        JsonNode small = second.at("/items/0");
        assertEquals(2, first.path("total").asInt());
        assertEquals(2, second.path("total").asInt());
        assertEquals(2, second.path("page").asInt());
        assertEquals(1, second.path("page_size").asInt());
        assertNotEquals(large.path("id"), small.path("id"));
        assertTrue(small.path("area_m2").asDouble() > 0 && small.path("area_m2").asDouble() < 50);
        assertEquals("Polygon", small.at("/geometry/type").asText());
        assertTrue(small.at("/point/0").asDouble() > 120.3);
        assertTrue(read(matrix + "pair&from_class=2&to_class=4&page_size=1&page=3", token).path("items").isEmpty());

        assertEquals(3, read(matrix + "baseline&class_id=2", token).path("total").asInt());
        assertEquals(2, read(matrix + "comparison&class_id=2", token).path("total").asInt());
        JsonNode net = read(matrix + "net&class_id=2", token);
        assertEquals(3, net.path("total").asInt());
        assertEquals(2, net.path("items").findValues("from_class").stream().filter(value -> value.asInt() == 2).count());
        assertEquals(1, net.path("items").findValues("to_class").stream().filter(value -> value.asInt() == 2).count());
        assertEquals(4, read(matrix + "all", token).path("total").asInt());
        assertEquals(422, get(matrix + "pair&from_class=1&to_class=2", token).getStatusCode().value());
        assertEquals(422, get((matrix + "all").replace("baseline_scope_revision=0", "baseline_scope_revision=9"), token)
                .getStatusCode().value());
    }

    private UUID image(String task, String filename) {
        return jdbc.queryForObject("""
                INSERT INTO images(task_id, filename, file_path, size_bytes, width, height, crs, bbox, patches_count)
                VALUES (?::uuid, ?, ?, 100, 200, 200, 'EPSG:4326', ST_MakeEnvelope(120,30,121,31,4326), 1)
                RETURNING id
                """, UUID.class, task, filename, filename);
    }

    private void addParcel(String token, String task, UUID image, int version, int landClass, double west, double width) {
        double east = west + width;
        double north = 30.1 + width;
        String rectangle = """
                {"type":"Polygon","coordinates":[[[%s,30.1],[%s,30.1],[%s,%s],[%s,%s],[%s,30.1]]]}
                """.formatted(west, east, east, north, west, north, west);
        var response = post("/api/v1/tasks/" + task + "/polygons", Map.of(
                "image_id", image, "base_version", version, "class_id", landClass, "geometry", parse(rectangle)), token);
        assertEquals(201, response.getStatusCode().value(), response.getBody());
    }

    private JsonNode read(String url, String token) {
        var response = get(url, token);
        assertEquals(200, response.getStatusCode().value(), response.getBody());
        return parse(response.getBody());
    }
}
