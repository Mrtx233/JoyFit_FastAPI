"""图片上传结果；不暴露上传人或物理存储路径。"""

from pydantic import Field

from app.schemas.common import ApiModel


class UploadImage(ApiModel):
    image_id: str = Field(alias="imageId")
    url: str
    content_type: str = Field(alias="contentType")
    width: int
    height: int
    size: int
