package com.lailcs.it;

import com.fasterxml.jackson.databind.JsonNode;
import com.lailcs.config.LegacyImageSources;
import com.lailcs.repo.InferenceRepository;
import com.lailcs.service.InferenceService;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import static org.junit.jupiter.api.Assertions.*;

class ImageScopeIT extends IntegrationTestBase {
    @Autowired InferenceRepository inferences;
    @Autowired InferenceService inferenceService;
    @Autowired LegacyImageSources migration;
    @TempDir Path files;

    private static final String POLYGON = """
            {"type":"Polygon","coordinates":[[[120.1,30.1],[120.4,30.1],[120.4,30.4],[120.1,30.1]]]}""";

    private UUID image(UUID task, String name) {
        return jdbc.queryForObject("""
            INSERT INTO images(task_id,filename,file_path,size_bytes,width,height,crs,bbox,patches_count)
            VALUES (?,?,?,100,200,200,'EPSG:4326',ST_MakeEnvelope(120,30,121,31,4326),1)
            RETURNING id
            """, UUID.class, task, name, name);
    }

    private void result(UUID task, UUID batch, UUID image, int cls) throws Exception {
        UUID id = UUID.randomUUID();
        Path file = files.resolve(id + ".geojson");
        Files.writeString(file, """
            {"type":"FeatureCollection","features":[{"type":"Feature","geometry":%s,
             "properties":{"class_id":%s,"confidence":0.8}}]}""".formatted(POLYGON, cls));
        inferences.insert(id,task,image,batch,"test",false,1);
        inferences.markRunning(id);
        inferences.markSucceeded(id,file.toString());
    }

    private JsonNode read(String path, String token) {
        var response = get(path, token);
        assertEquals(200, response.getStatusCode().value(), response.getBody());
        return parse(response.getBody());
    }

    @Test
    void overlappingPhotosKeepSeparatePolygonsStatsEditsAndExports() throws Exception {
        String token = login(SURVEYOR, PWD);
        UUID task = UUID.fromString(createTask(token, "重叠影像归属"));
        String base = "/api/v1/tasks/" + task;
        UUID first = image(task, "before.tif"), second = image(task, "after.tif");
        UUID batch = UUID.randomUUID();
        result(task, batch, first, 2);
        result(task, batch, second, 5);
        forceStatus(task.toString(),"inferring");
        assertEquals(1, inferenceService.commitResults(task,batch,"双图"));
        for (String route : new String[]{"polygons", "export"}) {
            assertEquals(2, read(base + "/" + route,token).path("features").size());
            assertEquals(1, read(base + "/" + route + "?image_id="+first,token).path("features").size());
        }
        var before = read(base+"/polygons?image_id="+first,token).path("features").get(0);
        assertEquals(first.toString(),before.at("/properties/image_id").asText());
        assertEquals(2,before.at("/properties/class_id").asInt());
        var after = read(base+"/stats?image_id="+second,token);
        assertEquals(1,after.at("/items/4/polygon_count").asInt());
        assertEquals(0,after.at("/items/1/polygon_count").asInt());
        assertTrue(after.path("coverage_ratio").asDouble()>0);
        // Simulate the old schema. Recover the exact original classes from the two raw files.
        jdbc.update("DELETE FROM polygon_image_sources WHERE task_id=?",task);
        assertEquals(409,get(base+"/polygons?image_id="+first,token).getStatusCode().value());
        migration.run(null);
        assertEquals(before,read(base+"/polygons?image_id="+first,token).path("features").get(0));
        var edited = patch("/api/v1/polygons/"+before.path("id").asText(),
                Map.of("class_id",4,"base_version",1), token);
        assertEquals(200,edited.getStatusCode().value(),edited.getBody());
        assertEquals(1,read(base+"/stats?image_id="+first,token).at("/items/3/polygon_count").asInt());
        assertEquals(after.path("items"),read(base+"/stats?image_id="+second,token).path("items"));
        assertEquals(1,read(base+"/stats?image_id="+first+"&version=1",token).at("/items/1/polygon_count").asInt());
        var add=post(base+"/polygons",Map.of("image_id",second,"base_version",2,"class_id",3,
                "geometry",parse(POLYGON)),token);
        assertEquals(201,add.getStatusCode().value(),add.getBody());
        assertEquals(2,read(base+"/polygons?image_id="+second,token).path("features").size());
        var outside = post(base+"/polygons",Map.of("image_id",second,"base_version",3,"class_id",4,
                "geometry",parse(POLYGON.replace("120.","125."))),token);
        assertEquals(422,outside.getStatusCode().value());
        assertEquals(404,get(base+"/stats?image_id="+UUID.randomUUID(),token).getStatusCode().value());
    }
}
